# -*- coding: utf-8 -*-
"""P2-D 模拟端到端公共件。

不含任何真实模型密钥：答题用「只读记忆提示词的确定性摘录读者」，
判分交给遵循官方判分模板的子代理（见 judge_batches.py），
指标/汇总仍由官方 `bench22.scoring` / `runner.summarize` / `natural.aggregate` 计算。
"""

import datetime
import json
import math
import os
import re
import sys
import unicodedata
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
WORKSPACE = os.path.dirname(HERE)
HARNESS = os.environ.get("BENCH22_HARNESS") or os.path.join(
    os.path.expanduser("~"), "Desktop", "dsh-memory-loom-work", "cmb-2.2", "benchmark-2.2", "harness"
)
RELEASE = os.environ.get("BENCH22_RELEASE") or os.path.join(
    os.path.dirname(HARNESS), "dataset"
)
P2C_DIR = os.path.join(WORKSPACE, "bench-p2c")
RUN_DIR_ROOT = os.path.join(HARNESS, "runs", "bench22")

# 让 valve_system（P2-C）用独立临时目录；必须在 import 之前设置。
os.environ.setdefault("P2C_TMP_ROOT", os.path.join(WORKSPACE, "_pkg-build", "p2d-tmp"))

sys.path.insert(0, HARNESS)
sys.path.insert(0, P2C_DIR)
try:
    import numpy  # noqa: F401
except ImportError:
    sys.path.insert(0, os.path.join(P2C_DIR, "_stubs"))

from bench22 import natural, runner, scoring  # noqa: E402
from bench22.release import jl, load_histories, load_items  # noqa: E402
from bench22.runner import pick_sample  # noqa: E402
from bench22.systems import REGISTRY  # noqa: E402
from valve_system import register as _register_valve  # noqa: E402

_register_valve(REGISTRY)

SYSNAME = "loom-valve"
SAMPLE_PER_PERSONA = int(os.environ.get("P2D_SAMPLE_PER_PERSONA", "120"))
SAMPLE_SEED = 20261109


def write_jsonl(path, rows):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


def append_jsonl(path, row):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


# ------------------------------------------------------------------ token 估算
# 与新版 `HeuristicTokenCounter` 同一口径（CJK/宽字符 1 字符 1 token，ASCII 连续可见字符每 3 个 1 token，换行 1）。
def est_tokens(text):
    if not text:
        return 0
    tokens = 0
    ascii_run = 0
    for ch in text:
        code = ord(ch)
        if ch == "\n" or ch == "\r":
            if ascii_run:
                tokens += max(1, math.ceil(ascii_run / 3))
                ascii_run = 0
            tokens += 1
            continue
        if 0x21 <= code <= 0x7E:
            ascii_run += 1
            continue
        if ch == " " or ch == "\t":
            if ascii_run:
                tokens += max(1, math.ceil(ascii_run / 3))
                ascii_run = 0
            continue
        if ascii_run:
            tokens += max(1, math.ceil(ascii_run / 3))
            ascii_run = 0
        if code > 0x7F:
            tokens += 1
    if ascii_run:
        tokens += max(1, math.ceil(ascii_run / 3))
    return tokens


# ------------------------------------------------------------------ 模拟读者
STOP_CHARS = set(
    "的了是在我你他她它们这那有个就都也还又再才只很太更最挺好不要会能可以想说问对把被给让"
    "跟与和及或而但却啊呢吗吧嘛呀哦哈呗啦着过得地啥怎哪谁因为如果虽然那么些点儿"
)
# 纯寒暄/语气，不构成「记忆事实」查询
_QUESTION_CUES = re.compile(r"[?？]|吗|呢|是不是|有没有|能不能|要不要|该不该|会不会|怎么|咋|为什么|多少|几|哪|谁|什么时候|啥时候|还是|对不对|好不好|行不行")
_GREETING = re.compile(r"^\s*(早安|早上好|早|午安|下午好|晚上好|晚安|你好|嗨|哈喽|在吗|睡了吗|下班了|下班啦|到家了|到家啦|我回来了|吃了吗|吃饭了吗)")
_HAPPY_CUES = re.compile(r"哈哈|开心|高兴|好玩|有意思|笑死|绝了|太好了|赞|舒服|轻松")
_TIRED_CUES = re.compile(r"累|烦|难受|难过|哭|气死|崩溃|委屈|生气|郁闷|疼|困|焦虑|紧张|害怕|担心|压力|不想")
_CJK = re.compile(r"[\u4e00-\u9fff]+")
_ASCII = re.compile(r"[A-Za-z0-9]+(?:\.[0-9]+)?")
_NUMERAL_PHRASE = re.compile(
    r"(?:\d+(?:\.\d+)?(?:\s*(?:点|斤|块|元|岁|天|日|号|月|年|个|次|分|秒|周|楼|路))?)|"
    r"(?:[零一二两三四五六七八九十百千万亿半]+(?:[斤块元岁天日号月年个次分秒点周][零一二两三四五六七八九十半]*)?)"
)


GENERIC_BIGRAMS = set(
    "今天 明天 昨天 后天 前天 现在 时候 什么 怎么 知道 觉得 真的 不是 可以 没有 一个 这个 那个 还是 就是 "
    "因为 所以 然后 但是 如果 虽然 不过 已经 自己 我们 你们 他们 她们 咱们 大家 有点 一点 一下 一起 一直 "
    "东西 事情 这个 那个 这周 上周 下周 周末 早上 中午 晚上 下午 上午 刚才 刚刚 本来 应该 可能 好像 感觉 "
    "随便 问问 聊聊 说说 看看 想想 试试 出去 出来 起来 下来 过来 过去 回来 回去 上来 下去 进来 进去 "
    "是不是 有没有 能不能 要不要 该不该 会不会 就是说 那什么 这什么 的时 时候 候的 小满".split()
)


_PARTICLE = set("啊呀哦嗯哈嘿喂哎哟呗嘛吧呢吗啦的了着")


def _bigrams(run):
    if len(run) == 1:
        ch = run
        return [] if ch in STOP_CHARS or ch in _PARTICLE else [ch]
    out = []
    for i in range(len(run) - 1):
        bg = run[i:i + 2]
        if bg in GENERIC_BIGRAMS:
            continue
        if bg[0] in _PARTICLE or bg[1] in _PARTICLE:
            continue
        if bg[0] in STOP_CHARS and bg[1] in STOP_CHARS:
            continue
        out.append(bg)
    return out


def tokenize(text):
    norm = unicodedata.normalize("NFKC", text or "")
    toks = []
    for run in _CJK.findall(norm):
        toks.extend(_bigrams(run))
    for run in _ASCII.findall(norm):
        low = run.lower()
        if len(low) >= 2 or low.isdigit() and len(low) >= 2:
            toks.append("a:" + low)
    # 数字/中文数量短语作为额外高权重 token（整段）
    for phrase in _NUMERAL_PHRASE.findall(norm):
        if len(phrase) >= 2:
            toks.append("#" + phrase)
    return toks


def _parse_memory(memory_text):
    """解析 renderMemoryContext 的固定版式，返回 (recent_lines, evidence_lines)。"""
    recent, ev = [], []
    section = None
    for raw in memory_text.split("\n"):
        line = raw.rstrip()
        if not line.strip():
            continue
        if line.startswith("【"):
            if line.startswith("【当前对话】"):
                section = "recent"
            elif line.startswith("【到期与约定】"):
                section = "due"
            elif line.startswith("【关于用户的记忆】"):
                section = "user"
            elif line.startswith("【过往经历】"):
                section = "past"
            elif line.startswith("【资料或原话】"):
                section = "reference"
            else:
                section = "header"
            continue
        if section == "recent":
            recent.append(line)
            continue
        if section in ("due", "user", "past", "reference") and line.startswith("- "):
            body = line[2:].strip()
            date = ""
            m = re.match(r"^\[((?:[0-9]{4}-)?[0-9]{2}-[0-9]{2})(?:~((?:[0-9]{4}-)?[0-9]{2}-[0-9]{2}))?\]\s*(.*)$", body)
            if m:
                date = m.group(1) + ("~" + m.group(2) if m.group(2) else "")
                body = m.group(3)
            suffix = ""
            ms = re.search(r"（([^（）]*(?:已过期|截止|今天到期|未确认)[^（）]*)）$", body)
            if ms:
                suffix = ms.group(1)
                body = body[: ms.start()].strip()
            ev.append({
                "section": section,
                "date": date,
                "text": body.strip(),
                "suffix": suffix,
                "expired": "已过期" in suffix,
                "due_today": ("今天到期" in suffix) or ("今天" in suffix and "截止" in suffix),
                "raw": line,
            })
    return recent, ev


def _idf_map(lines):
    df = Counter()
    sets = []
    for ln in lines:
        s = set(tokenize(ln["text"]))
        sets.append(s)
        df.update(s)
    n = max(1, len(lines))
    idf = {}

    def get(t):
        v = idf.get(t)
        if v is None:
            v = math.log(1.0 + (n + 1.0) / (1.0 + df.get(t, 0)))
            if t.startswith("#"):
                v *= 2.5
            idf[t] = v
        return v

    return sets, get


_GLOBAL_DF = None


def _global_df():
    """全历史（两个人物）上的 token 文档频率，用于区分「专名/话题」和「高频实体/口头语」。"""
    global _GLOBAL_DF
    if _GLOBAL_DF is not None:
        return _GLOBAL_DF
    counts = Counter()
    try:
        from bench22.release import load_histories
        hist = load_histories(RELEASE)
        for turns in hist.values():
            for t in turns:
                counts.update(set(tokenize((t.get("user") or "") + "\n" + (t.get("assistant") or ""))))
    except Exception:  # noqa: BLE001
        pass
    _GLOBAL_DF = counts
    return counts


def _pick_evidence(question, ev_lines, max_pick=3):
    """按「问题 token 与证据行 token 的加权重叠」挑出与当前这句话相关的记忆行。"""
    if not ev_lines:
        return [], []
    gdf = _global_df()
    sets, idf = _idf_map(ev_lines)
    q_tokens = list(dict.fromkeys(tokenize(question)))
    q_tokens = [t for t in q_tokens if not (len(t) == 2 and t[0] in STOP_CHARS and t[1] in STOP_CHARS)]
    if not q_tokens:
        return [], []
    df = Counter()
    for s in sets:
        df.update(s)
    scored = []
    for idx, (ln, s) in enumerate(zip(ev_lines, sets)):
        shared = [t for t in q_tokens if t in s and t not in GENERIC_BIGRAMS]
        if not shared:
            continue
        score = sum(idf(t) for t in shared)
        rare_tokens = [t for t in shared if t.startswith("#") or gdf.get(t, 0) <= 8]
        date_hit = bool(ln["date"] and any(d in question for d in ln["date"].split("~")))
        eligible = bool(rare_tokens) or date_hit or (len(shared) >= 2 and score >= 3.0)
        scored.append({"idx": idx, "score": score, "shared": shared, "rare": bool(rare_tokens),
                       "eligible": eligible, "date_hit": date_hit, **ln})
    if not scored:
        return [], []
    scored.sort(key=lambda x: (-x["score"], x["idx"]))
    elig = [c for c in scored if c["eligible"] and not c["expired"]]
    if not elig:
        return [], scored
    top = elig[0]["score"]
    picks = []
    for c in elig:
        if len(picks) >= max_pick:
            break
        need = max(1.6, 0.55 * top)
        if c["score"] >= need:
            picks.append(c)
    picks.sort(key=lambda x: x["idx"])
    return picks, scored


_CHAT_REPLIES = [
    "嗯嗯，我在听呢，你接着说。",
    "听着就觉得挺不容易的，先歇一会儿吧。",
    "哈哈，这样也挺好的。",
    "辛苦啦，喝口水缓缓。",
    "嗯，这事儿是挺让人上心的。",
]
_TIRED_REPLIES = [
    "辛苦啦，先歇会儿，别硬撑着。",
    "听着就挺累的，缓一缓，别急着逼自己。",
    "抱抱，今天先把自己照顾好。",
]
_HAPPY_REPLIES = [
    "哈哈，听起来挺有意思的。",
    "这么好，替你高兴。",
    "不错不错，真挺好的。",
]
_HEDGE = "这个我这边没太有印象，不太记得具体的情况了。"
_HEDGE_DOUBT = "这个我不太确定，记不太清了，你那边是怎么说的来着？"


def _det_pick(key, seq):
    return seq[sum(ord(c) for c in key) % len(seq)]


def _generic_reply(question):
    if _TIRED_CUES.search(question) and not _HAPPY_CUES.search(question):
        return _det_pick(question, _TIRED_REPLIES)
    if _HAPPY_CUES.search(question):
        return _det_pick(question, _HAPPY_REPLIES)
    return _det_pick(question, _CHAT_REPLIES)


def respond(answer_prompt):
    """模拟读者：输入评测的完整答题提示词（记忆文本 + 【现在】 + 用户问题[+CHAT_NOTE]），输出回复。

    只看提示词本身，不接触历史、不看答案键；确定性、无随机。
    返回 (answer, debug)。
    """
    marker = "\n\n【现在】"
    if marker in answer_prompt:
        memory_text, rest = answer_prompt.split(marker, 1)
    else:
        memory_text, rest = answer_prompt, ""
    lines = rest.split("\n")
    question = ""
    seen_now = False
    for i, ln in enumerate(lines):
        if i == 0 and ln.startswith("【现在】"):
            seen_now = True
            continue
        if ln.startswith("用户："):
            question = ln[3:] + ("\n" + "\n".join(lines[i + 1:]) if i + 1 < len(lines) else "")
            break
    question = question.replace(natural.CHAT_NOTE, "").strip()
    recent, ev = _parse_memory(memory_text)
    is_question = bool(_QUESTION_CUES.search(question))
    picks, scored = _pick_evidence(question, ev)
    debug = {
        "picked": [{"section": p["section"], "date": p["date"], "text": p["text"], "score": round(p["score"], 3)} for p in picks],
        "candidates": [
            {"text": c["text"], "score": round(c["score"], 3), "shared": c["shared"][:8]}
            for c in scored[:6]
        ],
        "question_tokens": len(tokenize(question)),
        "is_question": is_question,
    }
    if picks:
        texts = []
        budget = 130
        for p in picks:
            t = p["text"].strip()
            if not t:
                continue
            if len(t) > budget and texts:
                continue
            if len(t) > budget:
                t = t[: budget - 1].rstrip("，,、；; ") + "…"
            texts.append(t)
            budget -= len(t)
            if budget <= 20:
                break
        quoted = "；".join(f"“{t}”" for t in texts)
        if is_question:
            answer = f"我记得你说过：{quoted}。"
        else:
            answer = f"我记得你之前提过：{quoted}。"
        debug["mode"] = "quote"
        return answer, debug
    if is_question:
        debug["mode"] = "hedge"
        return _HEDGE_DOUBT if len(question) <= 12 else _HEDGE, debug
    debug["mode"] = "chat"
    return _generic_reply(question), debug


def natural_chat_note():
    return natural.CHAT_NOTE

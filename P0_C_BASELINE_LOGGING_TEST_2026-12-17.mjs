import test from 'node:test';
import assert from 'node:assert/strict';
import { ConsoleLogger } from '../dist/infrastructure/logging/console-logger.js';
import { redactLogFields, summarizeError, SENSITIVE_LOG_KEYS } from '../dist/application/ports/logger.js';
import { hostLogger } from '../dist/host/dsh/logger-adapter.js';
import { createLoomNext, defaultLoomConfig, Unauthorized } from '../dist/index.js';

function fakeHostCtx() {
	const calls = [];
	const ctx = {
		logger(name) {
			const record = (level) => (format, ...params) => calls.push({ name, level, format, params });
			return { debug: record('debug'), info: record('info'), warn: record('warn'), error: record('error') };
		}
	};
	return { ctx, calls };
}

test('日志脱敏：顶层与嵌套敏感字段统一替换为 [redacted:length]，且不修改入参', () => {
	assert.equal(SENSITIVE_LOG_KEYS.has('text'), true);
	const input = {
		text: '用户原始原话',
		task: 'maintenance',
		nested: { token: 'sk-secret', ok: 1 },
		list: [{ prompt: 'raw prompt' }, { keep: 'safe' }],
		deep: { deeper: { body: 'body-secret' } }
	};
	const out = redactLogFields(input);
	assert.equal(out.text, '[redacted:6]');
	assert.equal(out.task, 'maintenance');
	assert.equal(out.nested.token, '[redacted:9]');
	assert.equal(out.nested.ok, 1);
	assert.equal(out.list[0].prompt, '[redacted:10]');
	assert.equal(out.list[1].keep, 'safe');
	assert.equal(out.deep.deeper.body, '[redacted:11]');
	assert.equal(input.text, '用户原始原话', '不得修改调用方原对象');
	assert.equal(input.nested.token, 'sk-secret');
	assert.equal(redactLogFields(undefined), undefined);
});

test('日志脱敏：异常消息字段与 Error 对象不输出原文/堆栈，保留安全分类', () => {
	const error = new Unauthorized('无权访问 alice 的记忆：SELECT * FROM l0');
	const out = redactLogFields({
		message: '数据库错误：原文=秘密',
		error,
		nested: { error: new Error('nested secret value') }
	});
	const serialized = JSON.stringify(out);
	for (const raw of ['秘密', 'alice', 'SELECT', 'nested secret value', 'stack']) {
		assert.equal(serialized.includes(raw), false, `脱敏结果不得包含 ${raw}`);
	}
	assert.equal(out.message, `[redacted:${'数据库错误：原文=秘密'.length}]`);
	assert.equal(out.error.name, 'Unauthorized');
	assert.equal(out.error.code, 'unauthorized');
	assert.match(out.error.message, /^\[redacted:\d+\]$/);
	assert.equal(out.nested.error.name, 'Error');
	assert.match(out.nested.error.message, /^\[redacted:\d+\]$/);

	// 队列回调等位置使用：只保留 errorName / errorCode，不含 message
	assert.deepEqual(summarizeError(error), { errorName: 'Unauthorized', errorCode: 'unauthorized' });
	assert.deepEqual(summarizeError(new Error('raw secret message')), { errorName: 'Error' });
	assert.deepEqual(summarizeError('raw string error'), { errorName: 'string' });
	assert.deepEqual(summarizeError({ message: 'secret object' }), { errorName: 'object' });
});

test('日志脱敏：循环引用与非字符串敏感值不抛错且不泄露', () => {
	const cyclic = { text: 'secret', keep: 1 };
	cyclic.self = cyclic;
	const out = redactLogFields({ cyclic, token: { nested: 'raw-token' } });
	assert.equal(out.cyclic.text, '[redacted:6]');
	assert.equal(out.cyclic.keep, 1);
	assert.equal(out.cyclic.self, '[circular]');
	assert.equal(out.token, '[redacted]');
	assert.equal(JSON.stringify(out).includes('raw-token'), false);
});

test('E-03：hostLogger 的所有级别在写入宿主前统一脱敏（嵌套字段与异常对象）', () => {
	const { ctx, calls } = fakeHostCtx();
	const logger = hostLogger(ctx, 'svc');
	const err = new Error('raw exception message');
	for (const level of ['debug', 'info', 'warn', 'error']) {
		logger[level](`evt.${level}`, {
			text: 'raw user text',
			nested: { secret: 'sk-live-123' },
			error: err
		});
	}
	assert.equal(calls.length, 4);
	assert.deepEqual(calls.map((call) => call.level), ['debug', 'info', 'warn', 'error'], '日志级别不变');
	const joined = JSON.stringify(calls);
	for (const raw of ['raw user text', 'sk-live-123', 'raw exception message']) {
		assert.equal(joined.includes(raw), false, `宿主日志不得出现 ${raw}`);
	}
	for (const call of calls) {
		assert.equal(call.name, 'svc');
		assert.equal(call.format.startsWith('evt.'), true);
		assert.equal(call.format.endsWith(' %o'), true);
		const fields = call.params[0];
		assert.equal(fields.text, '[redacted:13]');
		assert.equal(fields.nested.secret, '[redacted:11]');
		assert.equal(fields.error.name, 'Error');
		assert.match(fields.error.message, /^\[redacted:\d+\]$/);
	}

	logger.info('plain.event');
	const plain = calls.at(-1);
	assert.equal(plain.format, 'plain.event');
	assert.equal(plain.params.length, 0);
});

test('E-03：宿主 logger 自身抛错时仍不影响业务（原有错误处理语义不变）', () => {
	const boom = () => {
		throw new Error('host logger down');
	};
	const ctx = { logger: () => ({ debug: boom, info: boom, warn: boom, error: boom }) };
	const logger = hostLogger(ctx, 'svc');
	assert.doesNotThrow(() => logger.error('evt', { text: 'secret' }));
});

test('ConsoleLogger 复用同一脱敏规则（顶层/嵌套/Error）', () => {
	const chunks = [];
	const original = process.stderr.write;
	process.stderr.write = (chunk) => {
		chunks.push(String(chunk));
		return true;
	};
	try {
		const logger = new ConsoleLogger('loom-test', 'debug');
		logger.info('sample.event', {
			text: 'raw text',
			nested: { token: 'tok-123' },
			error: new Error('boom raw')
		});
	} finally {
		process.stderr.write = original;
	}
	assert.equal(chunks.length, 1);
	const line = JSON.parse(chunks[0]);
	const serialized = JSON.stringify(line);
	for (const raw of ['raw text', 'tok-123', 'boom raw']) {
		assert.equal(serialized.includes(raw), false, `控制台日志不得出现 ${raw}`);
	}
	assert.equal(line.fields.text, '[redacted:8]');
	assert.equal(line.fields.nested.token, '[redacted:7]');
	assert.equal(line.fields.error.name, 'Error');
	assert.match(line.fields.error.message, /^\[redacted:\d+\]$/);
});

function captureLogger() {
	const entries = [];
	return {
		entries,
		logger: {
			debug: (event, fields) => entries.push({ level: 'debug', event, fields }),
			info: (event, fields) => entries.push({ level: 'info', event, fields }),
			warn: (event, fields) => entries.push({ level: 'warn', event, fields }),
			error: (event, fields) => entries.push({ level: 'error', event, fields })
		}
	};
}

test('E-04：队列失败回调不输出原始异常消息或异常对象，保留安全诊断与失败语义', async () => {
	const capture = captureLogger();
	const loom = createLoomNext(defaultLoomConfig(), { logger: capture.logger });
	const sensitive = '用户原文 secret-token-xyz /home/shaoz/private.db';
	const taskError = new Error(sensitive);
	taskError.code = 'E_BOOM';
	try {
		loom.runtime.start();
		const promise = loom.services.queue.submit({
			name: 'maintenance.reindex',
			run: async () => {
				throw taskError;
			}
		});
		await assert.rejects(promise, (error) => error === taskError, '任务失败仍按原异常 reject（语义不变）');
		await loom.services.queue.drain(1000);

		const failed = capture.entries.filter((entry) => entry.event === 'queue.task.failed');
		assert.equal(failed.length, 1);
		assert.equal(failed[0].level, 'error', '日志级别不变');
		assert.equal(failed[0].fields.task, 'maintenance.reindex');
		assert.equal('message' in failed[0].fields, false, '不得再记录原始 message 字段');
		assert.equal('error' in failed[0].fields, false, '不得记录异常对象本身');
		assert.equal(failed[0].fields.errorName, 'Error');
		assert.equal(failed[0].fields.errorCode, 'E_BOOM');
		const serialized = JSON.stringify(capture.entries);
		for (const raw of ['secret-token-xyz', 'private.db', '用户原文']) {
			assert.equal(serialized.includes(raw), false, `队列失败日志不得泄露 ${raw}`);
		}
	} finally {
		await loom.dispose();
	}
});

test('E-04：队列失败回调对非 Error 抛出不输出原始值', async () => {
	const capture = captureLogger();
	const loom = createLoomNext(defaultLoomConfig(), { logger: capture.logger });
	try {
		loom.runtime.start();
		const promise = loom.services.queue.submit({
			name: 'maintenance.non-error',
			run: async () => {
				throw 'raw-string-secret-42';
			}
		});
		await assert.rejects(promise, (error) => error === 'raw-string-secret-42');
		await loom.services.queue.drain(1000);
		const failed = capture.entries.filter((entry) => entry.event === 'queue.task.failed');
		assert.equal(failed.length, 1);
		assert.equal(failed[0].level, 'error');
		assert.equal(failed[0].fields.task, 'maintenance.non-error');
		assert.equal(failed[0].fields.errorName, 'string');
		assert.equal('message' in failed[0].fields, false);
		const serialized = JSON.stringify(capture.entries);
		assert.equal(serialized.includes('raw-string-secret-42'), false);
	} finally {
		await loom.dispose();
	}
});

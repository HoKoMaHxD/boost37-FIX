import { spawn } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { pythonExecutable } from '../src/python-reader.js';

const args = process.argv.slice(2);
if (args.length !== 1 || !/^[1-5]$/.test(args[0])) {
  console.error('استخدم npm run login:reader -- 1 لاختيار القارئ من 1 إلى 5.');
  process.exitCode = 1;
} else {
  const env = {};
  for (const key of ['PATH', 'HOME', 'TMPDIR', 'TEMP', 'TMP', 'SystemRoot', 'WINDIR', 'LANG', 'LC_ALL', 'SSL_CERT_FILE', 'SSL_CERT_DIR']) {
    if (process.env[key] !== undefined) env[key] = process.env[key];
  }
  env.PYTHONNOUSERSITE = '1';
  const child = spawn(pythonExecutable(process.env.PYTHON_BIN?.trim()),
    [fileURLToPath(new URL('../reader/one_time_login.py', import.meta.url)), args[0]],
    { env, stdio: 'inherit', shell: false });
  child.once('error', () => {
    console.error('تعذر تشغيل Python. نفذ npm run setup:reader أولًا.');
    process.exitCode = 1;
  });
  child.once('exit', code => { process.exitCode = code ?? 1; });
}

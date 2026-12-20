"""Owner-operated email login. Never resets passwords or prints credentials."""
import asyncio
import getpass
import json
import logging
import os
from pathlib import Path
import sys
import tempfile
from urllib.parse import urlsplit, parse_qs
import warnings

logging.disable(logging.CRITICAL)
warnings.filterwarnings('ignore')


class LoginError(Exception):
    pass


def parse_ticket(value):
    value = value.strip()
    if '://' in value:
        url = urlsplit(value)
        if (url.scheme != 'https' or url.netloc != 'discord.com'
                or url.fragment or 'reset' in url.path.lower()):
            raise LoginError('استخدم رابط الدخول لمرة واحدة من discord.com، وليس رابط تغيير كلمة المرور.')
        query = parse_qs(url.query, keep_blank_values=True)
        candidates = query.get('ticket', []) + query.get('token', [])
        if len(candidates) != 1:
            raise LoginError('لم أجد تذكرة دخول واحدة في الرابط.')
        value = candidates[0]
    if not value or len(value) > 8192 or any(ord(c) <= 32 or ord(c) > 126 for c in value):
        raise LoginError('تذكرة الدخول غير صالحة.')
    return value


def save_token(token, slot, directory):
    if not isinstance(token, str) or not token or len(token) > 2048 or any(ord(c) <= 32 or ord(c) > 126 for c in token):
        raise LoginError('رد تسجيل الدخول لا يحتوي على توكن صالح.')
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd, temporary = tempfile.mkstemp(prefix='.reader-login-', dir=directory)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as handle:
            json.dump({'token': token}, handle)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, directory / f'reader-token-{slot}.json')
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


async def login(http, route, email, ask_ticket, slot, directory):
    # The installed reader library manages its own HTTP transport. No copied
    # browser cookies, custom fingerprints or credential probing are added.
    response = await asyncio.wait_for(http.request(route('POST', '/auth/forgot'), json={'login': email}), 60)
    if not isinstance(response, dict) or response.get('mfa') or response.get('method') != 'one_time_login':
        raise LoginError('ديسكورد لم يوفّر الدخول لمرة واحدة لهذا الحساب. لم تتغير كلمة المرور أو بيانات القارئ.')
    ticket = parse_ticket(await ask_ticket())
    response = await asyncio.wait_for(http.request(route('POST', '/auth/one-time-login'), json={'ticket': ticket}), 60)
    if not isinstance(response, dict) or response.get('mfa'):
        raise LoginError('الدخول يحتاج تحققًا إضافيًا. لم تُحفظ بيانات جديدة.')
    save_token(response.get('token'), slot, directory)


async def main(slot):
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        raise LoginError('شغّل الأمر في طرفية تفاعلية. لا ترسل الرابط عبر وسيطات الأمر أو السجلات.')
    from dependencies import inspect_runtime
    report, discord = inspect_runtime()
    if discord is None:
        raise LoginError('متطلبات القارئ غير جاهزة. نفذ npm run setup:reader ثم npm run check:reader.')
    from discord.http import HTTPClient, Route
    print(f'تسجيل الدخول للقارئ {slot}. سيُطلب إرسال رابط إلى بريد حسابك.')
    print('عند النجاح سيُستبدل توكن هذا القارئ المحفوظ محليًا. أوقف النسخة العاملة قبل المتابعة.')
    with warnings.catch_warnings():
        warnings.simplefilter('error', getpass.GetPassWarning)
        email = getpass.getpass('بريد حساب القارئ (الإدخال مخفي) > ').strip()
    if '@' not in email or len(email) > 254 or any(c.isspace() for c in email):
        raise LoginError('أدخل بريد الحساب الصحيح.')
    async def ask_ticket():
        print('افتح البريد وانسخ رابط الدخول لمرة واحدة دون فتحه أو استهلاكه. لا تستخدم رابط إعادة تعيين كلمة المرور.')
        with warnings.catch_warnings():
            warnings.simplefilter('error', getpass.GetPassWarning)
            return getpass.getpass('رابط الدخول أو التذكرة (الإدخال مخفي) > ')
    http = HTTPClient(loop=asyncio.get_running_loop(), max_ratelimit_timeout=30.0)
    try:
        await login(http, Route, email, ask_ticket, slot, Path(__file__).resolve().parent.parent / 'data')
    finally:
        try:
            await http.close()
        except Exception:
            pass
    print(f'تم حفظ توكن القارئ {slot} دون عرضه. شغّل البوت ليقرأه. لم يُختبر اتصال Gateway بعد.')


if __name__ == '__main__':
    try:
        if len(sys.argv) != 2 or sys.argv[1] not in ('1', '2', '3', '4', '5'):
            raise LoginError('اختر رقم القارئ من 1 إلى 5.')
        asyncio.run(main(int(sys.argv[1])))
    except LoginError as error:
        print(str(error), file=sys.stderr)
        sys.exit(1)
    except (KeyboardInterrupt, EOFError):
        print('تم إلغاء الدخول.', file=sys.stderr)
        sys.exit(1)
    except Exception:
        # Raw API responses may contain credentials or email addresses.
        print('تعذر إكمال الدخول. قد يكون الرابط منتهيًا أو مستهلكًا، أو طُلب تحقق إضافي، أو تعذر الاتصال. لم تُعرض أي بيانات حساسة.', file=sys.stderr)
        sys.exit(1)

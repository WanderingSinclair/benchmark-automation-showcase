"""Hidden local key input and minimal .env loading; never prints a credential."""
import getpass
import os
from pathlib import Path
import re
import sys
import tempfile

ROOT = Path(__file__).resolve().parent
ENV_FILE = ROOT / '.env'
PATTERN = r'sk-or-v1-[A-Za-z0-9_-]{30,}'

def load_local_key(path=ENV_FILE):
    if not path.exists():
        return ''
    values = [line.split('=', 1)[1].strip() for line in path.read_text().splitlines()
              if line.startswith('OPENROUTER_API_KEY=')]
    if len(values) != 1 or not re.fullmatch(PATTERN, values[0]):
        raise ValueError('Invalid local OPENROUTER_API_KEY entry; rerun configure_openrouter_key.py.')
    return values[0]

def save_local_key(key, path=ENV_FILE):
    if not re.fullmatch(PATTERN, key):
        raise ValueError('Key 格式不正确，没有保存。')
    if path.is_symlink():
        raise ValueError('Refusing to replace a symlink.')
    lines = path.read_text().splitlines() if path.exists() else []
    lines = [line for line in lines if not line.startswith('OPENROUTER_API_KEY=')]
    lines.append('OPENROUTER_API_KEY=' + key)
    fd, temporary = tempfile.mkstemp(prefix='.env.', dir=path.parent)
    try:
        with os.fdopen(fd, 'w') as output:
            output.write('\n'.join(lines) + '\n')
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary): os.unlink(temporary)

def main():
    if not sys.stdin.isatty():
        raise SystemExit('请在自己的本地终端运行此命令。')
    key = getpass.getpass('粘贴 OpenRouter Key（输入不显示），然后按回车：').strip()
    try:
        save_local_key(key)
    except ValueError as error:
        raise SystemExit(str(error)) from None
    print('已保存到本地 .env（仅当前用户可读写，已加入 .gitignore）。')
    print('请在聊天里回复：已配置。无需发送 Key。')

if __name__ == '__main__': main()

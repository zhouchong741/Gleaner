"""Interactive entry point for a single local page on macOS."""
from datetime import datetime
from pathlib import Path
import subprocess,os,sys,tempfile
from analyze import prepare,analyze,HERE
from cloud import MODEL
from deepseek import MODEL as DEEPSEEK

def dialog(script):
    p=subprocess.run(['osascript','-e',script],capture_output=True,text=True)
    if p.returncode:
        if '-128' in p.stderr:raise SystemExit(0)
        raise RuntimeError('无法显示系统对话框')
    return p.stdout.strip()

def main():
    os.umask(0o077)
    # Keep any supplied key out of the preview, OCR and alternate provider processes.
    deepseek_key=os.environ.pop('DEEPSEEK_API_KEY','').strip()
    file=Path(sys.argv[1]) if len(sys.argv)>1 else Path(dialog(
        'POSIX path of (choose file with prompt "选择一页扫描件（TIFF、PNG 或 JPEG）" of type {"public.tiff","public.png","public.jpeg"})'))
    folder=HERE.parent/'output'/'pages'
    folder.mkdir(mode=0o700,parents=True,exist_ok=True)
    run=Path(tempfile.mkdtemp(dir=folder,prefix=datetime.now().strftime('%Y%m%d-%H%M%S-')))
    print('正在本地定位正文并排除卷头，请稍候。',flush=True)
    try:prepare(file,run)
    except ValueError as e:
        print(e)
        dialog('display dialog "未能自动裁切。只在您已手动裁去个人信息时选择「用整张图」。" buttons {"取消","用整张图"} default button 1 cancel button 1')
        prepare(file,run,True)
    subprocess.run(['open','-a','Preview',str(run/'body.png')],check=True)
    provider=dialog(f'''display dialog "请先在预览中核对正文。如有姓名、学校、班级等个人信息或缺题，请取消。选择服务后仅发送预览中的正文图片。\\n\\n默认使用 DeepSeek · {DEEPSEEK}（自备 API Key，按量计费）\\n也可选择 OpenAI · {MODEL}（使用 Codex 登录额度）" with title "拾题 · 选择识别模型" buttons {{"取消","OpenAI","DeepSeek"}} default button 3 cancel button 1
return button returned of result''').lower()
    if provider not in ('deepseek','openai'):return
    if provider=='deepseek':
        os.environ['DEEPSEEK_API_KEY']=deepseek_key or dialog('text returned of (display dialog "仅用于本次识别，不保存到文件。请输入 DeepSeek API Key。" default answer "" with hidden answer buttons {"取消","识别"} default button 2 cancel button 1)')
    del deepseek_key
    try:
        print('正在识别，请等待校对页打开。',flush=True)
        html=analyze(run,provider=provider)
    finally:
        os.environ.pop('DEEPSEEK_API_KEY',None)
    subprocess.run(['open','-a','Google Chrome',str(html)],check=True)

if __name__=='__main__':
    try:main()
    except (RuntimeError,ValueError,OSError,subprocess.SubprocessError) as exc:
        print('本次识别未完成。',str(exc)[:300],file=sys.stderr)
        sys.exit(1)

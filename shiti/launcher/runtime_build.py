"""Assemble a relocatable, offline app runtime with only the required wheels."""
from concurrent.futures import ThreadPoolExecutor
from functools import partial
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
VERSION = f"python{sys.version_info.major}.{sys.version_info.minor}"
LIB = Path(sys.base_prefix)/"lib"/VERSION
SITE = LIB/"site-packages"
WHEELS = ("numpy", "pillow", "pypdfium2")
PACKAGES = ("numpy", "PIL", "pypdfium2", "pypdfium2_raw", "pypdfium2_cfg")


def copy_files(dest):
    # Preserve the provider's individual Mach-O signatures. No symlink can
    # reach a package or dylib in the source environment after relocation.
    exe = dest/"bin/python3"
    exe.parent.mkdir(parents=True)
    shutil.copyfile(sys.executable, exe)
    exe.chmod(0o755)
    stdlib = dest/"lib"/VERSION
    ignore = shutil.ignore_patterns(
        "__pycache__", "*.pyc", "*.pyo", ".DS_Store", "tests", "test",
        "site-packages", "idlelib", "ensurepip", "venv", "config-*",
        "_tkinter.*", "tkinter", "turtle*", "turtledemo",
    )
    # copy() avoids source extended attributes and copies the mode.
    shutil.copytree(LIB, stdlib, ignore=ignore, copy_function=shutil.copy)
    packages = stdlib/"site-packages"
    for name in PACKAGES:
        shutil.copytree(SITE/name, packages/name, ignore=ignore, copy_function=shutil.copy)
    for module in WHEELS:
        meta, = SITE.glob(f"{module}-*.dist-info")
        target = packages/meta.name
        target.mkdir()
        for name in ("METADATA", "WHEEL", "LICENSE", "LICENSE.txt", "licenses"):
            src = meta/name
            if src.is_dir():
                shutil.copytree(src, target/name, copy_function=shutil.copy)
            elif src.is_file():
                shutil.copy(src, target/name)
        if not any(target.rglob("LICENSE*")):
            raise RuntimeError(f"未找到 {module} 的许可证。")
    if not (stdlib/"LICENSE.txt").is_file():
        raise RuntimeError("未找到 Python 的许可证。")
    return exe


def check_linkage(binary, *, root):
    subprocess.run(["/usr/bin/codesign", "--verify", "--strict", binary], check=True)
    deps = subprocess.check_output(["/usr/bin/otool", "-L", binary], text=True).splitlines()[1:]
    # The first dylib entry is its LC_ID_DYLIB, not an imported dependency.
    for row in deps[1 if binary.suffix == ".dylib" else 0:]:
        name = row.strip().split(" (compatibility version", 1)[0]
        if name.startswith(("/usr/lib/", "/System/Library/")):
            continue
        if name.startswith("@loader_path/"):
            lib = (binary.parent/name.removeprefix("@loader_path/")).resolve()
            if lib.is_relative_to(root) and lib.is_file():
                continue
        raise RuntimeError(f"不支持的外部动态库 {binary.name} → {name}")


SMOKE = """
import http.client, ssl, os, pathlib, sys, tempfile, subprocess
import numpy as np
from PIL import Image, ImageDraw
from importlib.metadata import version
import pypdfium2, pypdfium2_raw
base = pathlib.Path(sys.executable).resolve().parents[1]
assert pathlib.Path(sys.base_prefix).resolve()==base
assert all(pathlib.Path(p).resolve().is_relative_to(base) for p in sys.path if p)
assert ssl.create_default_context().cert_store_stats()['x509_ca']>0
assert np.isclose(np.fft.fft2(np.array([[1.0,2.0]])).real[0,0],3.0)
with tempfile.TemporaryDirectory() as folder:
    source = pathlib.Path(folder)/'空白 试卷.pdf'
    rendered = source.with_suffix('.png')
    page = Image.new('RGB',(420,590),'white')
    ImageDraw.Draw(page).rectangle([25,25,110,90],fill='black')
    page.save(source,format='PDF',resolution=150)
    for kind in ['TIFF','PNG','JPEG','WEBP']:
        file = source.with_suffix('.'+kind.lower())
        page.save(file, format=kind)
        with Image.open(file) as decoded:
            assert decoded.convert('RGB').size == page.size
    run=subprocess.run([sys.executable,'-I','-B',sys.argv[1],str(source),'1',str(rendered),'full'],
        check=True,capture_output=True,text=True)
    assert run.stdout.strip()=='1'
    with Image.open(rendered) as view:
        assert view.convert('L').getextrema()[0]<70
print('运行环境验证通过', sys.version.split()[0], *(m+' '+version(m) for m in ('numpy','Pillow','pypdfium2')))
"""


def build(contents):
    resources = contents/"Resources"
    resources.mkdir(parents=True,exist_ok=True)
    final = resources/"runtime"
    if final.exists() or final.is_symlink():
        raise RuntimeError("目标已存在，请在空的打包目录中构建。")
    with tempfile.TemporaryDirectory(dir=resources,prefix="runtime-stage-") as folder:
        stage = Path(folder)/"runtime"
        exe = copy_files(stage)
        native = [exe, *stage.rglob("*.dylib"), *stage.rglob("*.so")]
        with ThreadPoolExecutor(max_workers=4) as pool:
            list(pool.map(partial(check_linkage, root=stage), native))
        print(f"已校验 {len(native)} 个 Mach-O 的签名和动态链接。", flush=True)
        subprocess.run([exe, "-I", "-B", "-c", SMOKE, ROOT/"teacher.py"], check=True,
                       env={"HOME":folder, "TMPDIR":folder, "LANG":"en_US.UTF-8",
                            "PATH":"/usr/bin:/bin"}, cwd=folder)
        stage.rename(final)
    return final/"bin/python3"


if __name__ == "__main__":
    print(build(Path(sys.argv[1]).resolve()))

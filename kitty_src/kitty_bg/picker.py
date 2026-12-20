from __future__ import annotations

import os
import random
import shutil
import subprocess
import time
from pathlib import Path

from .config import BACKGROUNDS_DIR, CURRENT_BACKGROUND_LINK, Config, ensure_dirs


def list_images(folder: str, extensions: tuple[str, ...]) -> list[Path]:
    root = Path(os.path.expanduser(folder))
    if not root.is_dir():
        return []
    exts = {e.lower() for e in extensions}
    out: list[Path] = []
    for dirpath, _dirs, files in os.walk(root):
        for name in files:
            p = Path(dirpath) / name
            if p.suffix.lower() in exts:
                out.append(p)
    out.sort()
    return out


def pick_random_image(cfg: Config) -> Path:
    imgs = list_images(cfg.pasta, cfg.extensoes)
    if not imgs:
        raise FileNotFoundError(f"Nenhuma imagem encontrada em: {cfg.pasta}")
    return random.choice(imgs)


def _magick_bin() -> str | None:
    return shutil.which("magick") or shutil.which("convert")


def _open_static_frame(src: Path, frame_mode: str = "first"):
    """Abre um quadro de imagem; para WebP/GIF animado permite escolher o quadro."""
    from PIL import Image  # type: ignore

    image = Image.open(src)
    try:
        frame_count = int(getattr(image, "n_frames", 1))
        if frame_count > 1:
            mode = str(frame_mode or "first").lower()
            index = 0 if mode == "first" else (frame_count - 1 if mode == "last" else frame_count // 2)
            image.seek(index)
    except (EOFError, OSError):
        pass
    return image.convert("RGBA")


def darken_with_pillow(src: Path, dst: Path, escurecer: int, frame_mode: str = "first") -> Path:
    from PIL import Image  # type: ignore

    img = _open_static_frame(src, frame_mode)
    # escurecer = -100..100 => negativo clareia (blend branco), positivo escurece (blend preto)
    val = max(-100, min(100, int(escurecer)))
    factor = abs(val) / 100.0
    if factor > 0:
        if val > 0:
            other = Image.new("RGBA", img.size, (0, 0, 0, 255))
        else:
            other = Image.new("RGBA", img.size, (255, 255, 255, 255))
        img = Image.blend(img, other, factor)
    dst.parent.mkdir(parents=True, exist_ok=True)
    # salva como PNG para evitar artefatos e manter consistência
    img.convert("RGB").save(dst, format="PNG")
    return dst


def darken_with_magick(src: Path, dst: Path, escurecer: int) -> Path:
    magick = _magick_bin()
    if not magick:
        raise RuntimeError("ImageMagick não encontrado (magick/convert)")
    dst.parent.mkdir(parents=True, exist_ok=True)
    val = max(-100, min(100, int(escurecer)))
    fill = "black" if val >= 0 else "white"
    cmd = [magick, str(src), "-fill", fill, "-colorize", f"{abs(val)}%", str(dst)]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"magick falhou: {r.stderr.strip() or r.stdout.strip()}")
    return dst


def darken_image(src: Path, dst: Path, escurecer: int, frame_mode: str = "first") -> tuple[Path, str]:
    """Escurece imagem. Retorna (caminho, metodo)."""
    try:
        return darken_with_pillow(src, dst, escurecer, frame_mode), "pillow"
    except Exception as e_pil:
        try:
            return darken_with_magick(src, dst, escurecer), "magick"
        except Exception as e_magick:
            raise RuntimeError(f"falha ao escurecer (pillow: {e_pil}; magick: {e_magick})")


def make_background(cfg: Config, src: Path | None = None) -> dict:
    """Escolhe (ou usa) imagem, gera fundo escurecido, retorna metadados."""
    ensure_dirs()
    cfg = cfg.normalized()
    errors = []
    candidates = [src] if src is not None else []
    if not candidates:
        # tenta algumas imagens aleatórias (arquivos corrompidos existem no meio)
        imgs = list_images(cfg.pasta, cfg.extensoes)
        if not imgs:
            raise FileNotFoundError(f"Nenhuma imagem encontrada em: {cfg.pasta}")
        random.shuffle(imgs)
        candidates = imgs[:10]
    last_err = None
    for source in candidates:
        try:
            ts = time.strftime("%Y%m%d-%H%M%S")
            nonce = f"{time.time_ns() % 1_000_000_000:09d}"
            dst = BACKGROUNDS_DIR / f"bg_{ts}_{nonce}.png"
            out, method = darken_image(source, dst, cfg.escurecer, getattr(cfg, "webp_frame", "first"))
            set_current_background(str(out))
            return {
                "source": str(source),
                "source_name": source.name,
                "output": str(out),
                "escurecer": cfg.escurecer,
                "method": method,
            }
        except Exception as e:
            last_err = e
            errors.append(f"{getattr(source,'name',source)}: {e}")
            continue
    raise RuntimeError(f"falha ao gerar fundo após {len(candidates)} tentativa(s): {last_err}")


def set_current_background(image_path: str) -> str:
    """Atualiza symlink estável usado como fallback no kitty.conf (evita flash preto)."""
    ensure_dirs()
    target = Path(image_path).resolve()
    link = CURRENT_BACKGROUND_LINK
    tmp = link.with_name(link.name + ".tmp")
    try:
        if tmp.exists() or tmp.is_symlink():
            tmp.unlink()
        tmp.symlink_to(target)
        tmp.replace(link)
    except Exception:
        # fallback: cópia (ex.: FS sem symlink)
        try:
            shutil.copy2(target, link)
        except Exception:
            pass
    return str(link)


def _current_background_target() -> Path | None:
    link = CURRENT_BACKGROUND_LINK
    try:
        if link.is_symlink():
            return link.resolve()
        if link.exists():
            return link.resolve()
    except Exception:
        return None
    return None


def cleanup_old_backgrounds(keep: int = 30) -> list[str]:
    ensure_dirs()
    protected = _current_background_target()
    files = sorted(BACKGROUNDS_DIR.glob("bg_*.png"), key=lambda p: p.stat().st_mtime, reverse=True)
    removed: list[str] = []
    for p in files[keep:]:
        try:
            rp = p.resolve()
            if protected is not None and rp == protected:
                continue
            p.unlink()
            removed.append(str(p))
        except Exception:
            pass
    return removed

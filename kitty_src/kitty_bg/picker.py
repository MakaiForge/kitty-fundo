from __future__ import annotations

import json
import os
import random
import shutil
import subprocess
import threading
import time
from pathlib import Path

from .config import BACKGROUNDS_DIR, BACKGROUND_MANIFEST, CURRENT_BACKGROUND_LINK, Config, ensure_dirs

_MANIFEST_LOCK = threading.Lock()


def _read_manifest() -> dict:
    try:
        data = json.loads(BACKGROUND_MANIFEST.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _write_manifest(data: dict) -> None:
    tmp = BACKGROUND_MANIFEST.with_name(f"{BACKGROUND_MANIFEST.name}.{threading.get_ident()}.tmp")
    try:
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        tmp.replace(BACKGROUND_MANIFEST)
    except Exception:
        try:
            BACKGROUND_MANIFEST.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        except Exception:
            pass


def _manifest_add(path: Path, meta: dict) -> None:
    with _MANIFEST_LOCK:
        data = _read_manifest()
        data[path.name] = meta
        _write_manifest(data)


def _cached_backgrounds(cfg: Config) -> list[dict]:
    frame = getattr(cfg, "webp_frame", "first")
    max_w = int(getattr(cfg, "background_max_width", 1920) or 0)
    max_h = int(getattr(cfg, "background_max_height", 1080) or 0)
    data = _read_manifest()
    out = []
    for name, meta in data.items():
        try:
            if int(meta.get("escurecer", -999)) != int(cfg.escurecer):
                continue
            if str(meta.get("webp_frame", "first")) != str(frame):
                continue
            # entradas antigas sem max size continuam válidas (max=0 no meta)
            if int(meta.get("max_w", 0)) != max_w or int(meta.get("max_h", 0)) != max_h:
                continue
            p = BACKGROUNDS_DIR / name
            if not p.is_file():
                continue
            out.append({"path": p, "name": name, "meta": meta})
        except Exception:
            continue
    return out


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
    out.sort(key=str)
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


def darken_with_pillow(src: Path, dst: Path, escurecer: int, frame_mode: str = "first",
                       max_w: int = 0, max_h: int = 0) -> Path:
    from PIL import Image  # type: ignore

    img = _open_static_frame(src, frame_mode).convert("RGB")
    # escurecer = -100..100 => negativo clareia (blend branco), positivo escurece (blend preto)
    val = max(-100, min(100, int(escurecer)))
    factor = abs(val) / 100.0
    if factor > 0:
        if val > 0:
            other = Image.new("RGB", img.size, (0, 0, 0))
        else:
            other = Image.new("RGB", img.size, (255, 255, 255))
        img = Image.blend(img, other, factor)
    # downscale: reduz custo do PIL e da transferência do kitty
    if (max_w and max_w > 0) or (max_h and max_h > 0):
        limit = (max_w or img.width, max_h or img.height)
        if img.width > limit[0] or img.height > limit[1]:
            img.thumbnail(limit, Image.LANCZOS)
    dst.parent.mkdir(parents=True, exist_ok=True)
    # salva como PNG para evitar artefatos e manter consistência
    img.save(dst, format="PNG")
    return dst


def darken_with_magick(src: Path, dst: Path, escurecer: int, max_w: int = 0, max_h: int = 0) -> Path:
    magick = _magick_bin()
    if not magick:
        raise RuntimeError("ImageMagick não encontrado (magick/convert)")
    dst.parent.mkdir(parents=True, exist_ok=True)
    val = max(-100, min(100, int(escurecer)))
    fill = "black" if val >= 0 else "white"
    cmd = [magick, str(src), "-fill", fill, "-colorize", f"{abs(val)}%"]
    if max_w and max_h:
        cmd += ["-resize", f"{max_w}x{max_h}>"]
    cmd.append(str(dst))
    # timeout: sem ele, um magick travado segura o lock do apply para sempre
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=20)
    if r.returncode != 0:
        raise RuntimeError(f"magick falhou: {r.stderr.strip() or r.stdout.strip()}")
    return dst


def darken_image(src: Path, dst: Path, escurecer: int, frame_mode: str = "first",
                 max_w: int = 0, max_h: int = 0) -> tuple[Path, str]:
    """Escurece imagem (e reduz ao limite). Retorna (caminho, metodo)."""
    try:
        return darken_with_pillow(src, dst, escurecer, frame_mode, max_w, max_h), "pillow"
    except Exception as e_pil:
        try:
            return darken_with_magick(src, dst, escurecer, max_w, max_h), "magick"
        except Exception as e_magick:
            raise RuntimeError(f"falha ao escurecer (pillow: {e_pil}; magick: {e_magick})")


def make_background(cfg: Config, src: Path | None = None, *, force: bool = False) -> dict:
    """Reaproveita fundo já convertido; se não houver, gera um novo."""
    ensure_dirs()
    cfg = cfg.normalized()
    if src is None and not force:
        cached = _cached_backgrounds(cfg)
        # Com <4 fundos elegiveis (mesmo escurecer/frame/tamanho), sortear do
        # cache reaplica a MESMA imagem pra sempre (e a rotacao fica presa em
        # 1-2 fotos) — gera uma nova em vez disso (o cache cresce ate ter
        # variedade e o sorteio exclui a atual). O limiar 4 evita o ciclo de
        # 2 fotos quando o cache esta pequeno.
        current = _current_background_target()
        pool = [c for c in cached if current is None or c["path"].resolve() != current]
        if len(cached) >= 4 and pool:
            item = random.choice(pool)
            set_current_background(str(item["path"]))
            return {
                "source": str(item["meta"].get("source", "")),
                "source_name": str(item["meta"].get("source_name", item["name"])),
                "output": str(item["path"]),
                "escurecer": cfg.escurecer,
                "method": "cached",
                "cached": True,
            }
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
    max_w = int(getattr(cfg, "background_max_width", 1920) or 0)
    max_h = int(getattr(cfg, "background_max_height", 1080) or 0)
    for source in candidates:
        try:
            ts = time.strftime("%Y%m%d-%H%M%S")
            nonce = f"{time.time_ns() % 1_000_000_000:09d}"
            dst = BACKGROUNDS_DIR / f"bg_{ts}_{nonce}.png"
            out, method = darken_image(source, dst, cfg.escurecer, getattr(cfg, "webp_frame", "first"), max_w, max_h)
            set_current_background(str(out))
            _manifest_add(out, {
                "source": str(source),
                "source_name": source.name,
                "escurecer": cfg.escurecer,
                "webp_frame": getattr(cfg, "webp_frame", "first"),
                "max_w": max_w,
                "max_h": max_h,
                "created_at": time.time(),
            })
            return {
                "source": str(source),
                "source_name": source.name,
                "output": str(out),
                "escurecer": cfg.escurecer,
                "method": method,
                "cached": False,
            }
        except Exception as e:
            last_err = e
            errors.append(f"{getattr(source,'name',source)}: {e}")
            continue
    raise RuntimeError(f"falha ao gerar fundo após {len(candidates)} tentativa(s): {last_err}")


def warm_backgrounds(cfg: Config, target: int = 12) -> dict:
    """Deixa fundos prontos para os próximos applys (sem converter na hora)."""
    ensure_dirs()
    cfg = cfg.normalized()
    target = max(1, min(60, int(target)))
    have = len(_cached_backgrounds(cfg))
    made = 0
    while have < target:
        meta = make_background(cfg, force=True)
        if not meta.get("output"):
            break
        have += 1
        made += 1
    return {"ok": True, "target": target, "available": have, "generated_now": made}


def set_current_background(image_path: str) -> str:
    """Atualiza symlink estável usado como fallback no kitty.conf (evita flash preto)."""
    ensure_dirs()
    target = Path(image_path).resolve()
    link = CURRENT_BACKGROUND_LINK
    tmp = link.with_name(f"{link.name}.{threading.get_ident()}.tmp")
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
    if removed:
        with _MANIFEST_LOCK:
            data = _read_manifest()
            changed = False
            for name in removed:
                if Path(name).name in data:
                    data.pop(Path(name).name)
                    changed = True
            if changed:
                _write_manifest(data)
    return removed

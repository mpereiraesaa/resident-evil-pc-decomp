"""Seamless high-resolution material textures for the Room3D mansion, generated
from the HD background art.

    make_texture.py generate NAME --prompt "..." [--ref crop.png] [--init crop.png --strength 0.55]
                    [--seeds 4] [--size 1024]
        SDXL with circular padding (every tile wraps). Text to image, or
        img2img from --init; the result takes the colour statistics of the
        HD-art crop --ref. Writes texgen/candidates/NAME-SEED.png.

    make_texture.py upscale CANDIDATE.png --out texgen/library/NAME.png [--final 4096]
        Real-ESRGAN x4 on a wrapped copy, so the 4K tile stays seamless.

    make_texture.py crop ROOM CAM x0 y0 x1 y1 --out crop.png
        A crop of a camera's HD art (1280x960 pixels) to use as --ref.
"""
import argparse
import sys
from pathlib import Path

import numpy as np
import torch
from PIL import Image

ROOT = Path(__file__).resolve().parent
BUILD = ROOT.parent
NEGATIVE = ("cracks, crackle, cobweb pattern, mosaic, text, watermark, logo, signature, frame, border, vignette, perspective, people, furniture, "
            "shadow gradient, lighting falloff, blurry, lowres, jpeg artifacts, seam")


def circular(model):
    """Make every 2D convolution wrap at the edges: the image tiles."""
    for module in model.modules():
        if isinstance(module, torch.nn.Conv2d):
            module.padding_mode = "circular"


def pipeline(img2img, tile=True):
    from diffusers import AutoencoderKL, StableDiffusionXLImg2ImgPipeline, StableDiffusionXLPipeline
    vae = AutoencoderKL.from_pretrained("madebyollin/sdxl-vae-fp16-fix", torch_dtype=torch.float16)
    cls = StableDiffusionXLImg2ImgPipeline if img2img else StableDiffusionXLPipeline
    pipe = cls.from_pretrained("stabilityai/stable-diffusion-xl-base-1.0", vae=vae, torch_dtype=torch.float16,
                               variant="fp16", use_safetensors=True)
    if tile:
        circular(pipe.unet)
        circular(pipe.vae)
    # 6 GB of VRAM (5.7 usable): weights stream to the GPU layer by layer.
    pipe.enable_sequential_cpu_offload()
    pipe.enable_attention_slicing()
    pipe.vae.enable_slicing()
    return pipe


def tileable_reference(path, size):
    """The reference crop as a size x size square that already wraps (a 2 x 2
    mirror), so img2img does not start from a hard seam."""
    image = Image.open(path).convert("RGB").resize((size // 2, size // 2), Image.LANCZOS)
    a = np.asarray(image)
    top = np.concatenate([a, a[:, ::-1]], axis=1)
    return Image.fromarray(np.concatenate([top, top[::-1]], axis=0))


def match_colours(image, reference, lift=0.0):
    """Give `image` the reference crop's colour statistics (mean and spread
    per channel in Lab): the model invents the structure, the HD art keeps
    the palette."""
    from skimage import color
    a = color.rgb2lab(np.asarray(image, np.float32) / 255.0)
    r = color.rgb2lab(np.asarray(Image.open(reference).convert("RGB"), np.float32) / 255.0)
    # Lightness: the reference's mean, the generated contrast (a crop's shade
    # and joints would otherwise darken it); colour: the reference's tint.
    a[..., 0] = a[..., 0] - a[..., 0].mean() + np.percentile(r[..., 0], 60) + lift
    for c in (1, 2):
        a[..., c] = (a[..., c] - a[..., c].mean()) * 0.6 + r[..., c].mean()
    rgb = np.clip(color.lab2rgb(a), 0, 1)
    return Image.fromarray((rgb * 255 + 0.5).astype(np.uint8))


def generate(args):
    pipe = pipeline(bool(args.init), tile=not args.picture)
    out = ROOT / "candidates"
    out.mkdir(parents=True, exist_ok=True)
    if args.picture:
        # A whole picture (a rug), not a tile: the init image as it is, at
        # --size wide and its own aspect.
        init = Image.open(args.init).convert("RGB")
        h = int(round(args.size * args.aspect / 64)) * 64
        reference = init.resize((args.size, h), Image.LANCZOS)
    else:
        if args.init and args.wrapped_init:
            # A start image that already wraps (a generated layout): as it is,
            # not shrunk into a 2 x 2 mirror (which halves its scale and shows
            # as a kaleidoscope when it holds few large features).
            reference = Image.open(args.init).convert("RGB").resize((args.size, args.size), Image.LANCZOS)
        else:
            reference = tileable_reference(args.init, args.size) if args.init else None
    prompt = args.prompt + (", flat even lighting, top-down orthographic, 8k detail" if args.picture else
                            ", seamless tileable texture, flat even lighting, top-down orthographic, 8k detail")
    for k in range(args.seeds):
        seed = args.seed + k
        generator = torch.Generator("cuda").manual_seed(seed)
        if reference is not None:
            image = pipe(prompt=prompt, negative_prompt=NEGATIVE + args.negative, image=reference, strength=args.strength,
                         num_inference_steps=args.steps, guidance_scale=args.guidance, generator=generator).images[0]
        else:
            image = pipe(prompt=prompt, negative_prompt=NEGATIVE + args.negative, width=args.size, height=args.size,
                         num_inference_steps=args.steps, guidance_scale=args.guidance, generator=generator).images[0]
        if args.ref:
            image = match_colours(image, args.ref, args.lift)
        path = out / f"{args.name}-{seed}.png"
        image.save(path)
        print(path)


def upscale(args):
    from spandrel import ModelLoader
    model = ModelLoader().load_from_file(str(ROOT / "models/RealESRGAN_x4plus.pth")).eval().cuda().half()
    image = np.asarray(Image.open(args.candidate).convert("RGB")).astype(np.float32) / 255.0
    h, w = image.shape[:2]
    pad = 32
    wrapped = np.pad(image, ((pad, pad), (pad, pad), (0, 0)), mode="reflect" if args.picture else "wrap")
    tile = 256
    scale = 4
    out = np.zeros((h * scale, w * scale, 3), np.float32)
    with torch.no_grad():
        for y in range(0, h, tile):
            for x in range(0, w, tile):
                block = wrapped[y:y + tile + 2 * pad, x:x + tile + 2 * pad]
                t = torch.from_numpy(block).permute(2, 0, 1)[None].cuda().half()
                r = model(t)[0].permute(1, 2, 0).float().cpu().numpy()
                r = r[pad * scale:(pad + min(tile, h - y)) * scale, pad * scale:(pad + min(tile, w - x)) * scale]
                out[y * scale:y * scale + r.shape[0], x * scale:x * scale + r.shape[1]] = r
    result = Image.fromarray(np.clip(out * 255.0 + 0.5, 0, 255).astype(np.uint8))
    if result.size[0] != args.final:
        result = result.resize((args.final, round(args.final * result.size[1] / result.size[0])), Image.LANCZOS)
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    result.save(args.out, optimize=True)
    print(args.out, result.size)


def refine(args):
    """Real detail at full resolution: img2img at low strength over
    overlapping tiles of an upscaled image (feathered where they meet), so
    the model redraws pile, grain and veins at the final scale instead of the
    upscaler's smooth guesses. A seamless texture is refined on a wrapped
    canvas so it stays seamless."""
    pipe = pipeline(True, tile=False)
    image = np.asarray(Image.open(args.image).convert("RGB"), np.float32)
    h, w = image.shape[:2]
    t, o = args.tile, args.overlap
    step = t - o
    wrap = not args.picture
    pad = o if wrap else 0
    canvas = np.pad(image, ((pad, pad), (pad, pad), (0, 0)), mode="wrap") if wrap else image.copy()
    H, W = canvas.shape[:2]
    acc = np.zeros_like(canvas)
    weight = np.zeros(canvas.shape[:2], np.float32)
    ramp = np.minimum(np.arange(t) + 1, np.arange(t)[::-1] + 1).astype(np.float32)
    ramp = np.minimum(ramp / max(o, 1), 1.0)
    mask = np.outer(ramp, ramp)
    ys = list(range(0, max(H - t, 0) + 1, step)) + ([H - t] if (H - t) % step else [])
    xs = list(range(0, max(W - t, 0) + 1, step)) + ([W - t] if (W - t) % step else [])
    prompt = args.prompt + ", extremely detailed, sharp, high resolution macro photograph"
    for k, y in enumerate(ys):
        for x in xs:
            block = Image.fromarray(np.clip(canvas[y:y + t, x:x + t], 0, 255).astype(np.uint8))
            generator = torch.Generator("cuda").manual_seed(args.seed + k * 1000 + x)
            out = pipe(prompt=prompt, negative_prompt=NEGATIVE + args.negative, image=block, strength=args.strength,
                       num_inference_steps=args.steps, guidance_scale=args.guidance, generator=generator).images[0]
            acc[y:y + t, x:x + t] += np.asarray(out, np.float32) * mask[..., None]
            weight[y:y + t, x:x + t] += mask
        print(f"row {k + 1}/{len(ys)}", file=sys.stderr, flush=True)
    result = acc / np.maximum(weight, 1e-6)[..., None]
    if wrap:
        result = result[pad:pad + h, pad:pad + w]
    if args.ref:
        result = np.asarray(match_colours(Image.fromarray(np.clip(result, 0, 255).astype(np.uint8)), args.ref,
                                          args.lift), np.float32)
    Image.fromarray(np.clip(result, 0, 255).astype(np.uint8)).save(args.out, optimize=True)
    print(args.out)


def crop(args):
    art = BUILD / "hd-backgrounds" / f"Stage{args.room[4]}" / f"RC{args.room[4]}{args.room[5:7]}{args.camera:X}.webp"
    Image.open(art).convert("RGB").crop((args.x0, args.y0, args.x1, args.y1)).save(args.out)
    print(args.out)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    g = sub.add_parser("generate")
    g.add_argument("name")
    g.add_argument("--prompt", required=True)
    g.add_argument("--ref", help="HD-art crop whose colours the result takes")
    g.add_argument("--picture", action="store_true", help="a whole picture from --init, not a seamless tile")
    g.add_argument("--aspect", type=float, default=1.0, help="height / width of a --picture")
    g.add_argument("--negative", default="", help="extra negative prompt terms")
    g.add_argument("--lift", type=float, default=0.0, help="Lab lightness added after matching")
    g.add_argument("--init", help="start image for img2img (a joint-free crop); else text only")
    g.add_argument("--wrapped-init", action="store_true", help="--init already wraps: use it as is, not mirrored")
    g.add_argument("--strength", type=float, default=0.6)
    g.add_argument("--seeds", type=int, default=4)
    g.add_argument("--seed", type=int, default=1000)
    g.add_argument("--size", type=int, default=1024)
    g.add_argument("--steps", type=int, default=30)
    g.add_argument("--guidance", type=float, default=6.5)
    u = sub.add_parser("upscale")
    u.add_argument("candidate")
    u.add_argument("--out", required=True)
    u.add_argument("--final", type=int, default=4096, help="width of the result")
    u.add_argument("--picture", action="store_true", help="a whole picture: edges mirrored, not wrapped")
    f = sub.add_parser("refine")
    f.add_argument("image")
    f.add_argument("--out", required=True)
    f.add_argument("--prompt", required=True)
    f.add_argument("--ref", help="HD-art crop whose colours the result keeps")
    f.add_argument("--lift", type=float, default=0.0)
    f.add_argument("--negative", default="")
    f.add_argument("--picture", action="store_true", help="a whole picture: not wrapped")
    f.add_argument("--strength", type=float, default=0.3)
    f.add_argument("--tile", type=int, default=1024)
    f.add_argument("--overlap", type=int, default=192)
    f.add_argument("--steps", type=int, default=30)
    f.add_argument("--guidance", type=float, default=6.0)
    f.add_argument("--seed", type=int, default=9000)
    c = sub.add_parser("crop")
    c.add_argument("room")
    c.add_argument("camera", type=int)
    for k in ("x0", "y0", "x1", "y1"):
        c.add_argument(k, type=int)
    c.add_argument("--out", required=True)
    args = parser.parse_args()
    if args.command == "crop":
        return crop(args)
    # One GPU (6 GB) shared by every agent: jobs queue on this lock instead
    # of running out of memory together.
    import fcntl
    with open(ROOT / "gpu.lock", "w") as lock:
        print("waiting for the GPU lock...", file=sys.stderr, flush=True)
        fcntl.flock(lock, fcntl.LOCK_EX)
        {"generate": generate, "upscale": upscale, "refine": refine}[args.command](args)


if __name__ == "__main__":
    sys.exit(main())

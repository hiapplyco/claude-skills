#!/usr/bin/env python3
"""
Gemini Vision - Direct API Wrapper

Generate images (Nano Banana) and videos (Veo 3) using Google's Gemini API directly.
No Gemini CLI required - calls the API directly for reliability.

Usage:
    python gemini_vision.py --operation banana --prompt "Your prompt" --output-dir ./output
    python gemini_vision.py --operation veo --prompt "Animate this" --aspect-ratio 16:9
    python gemini_vision.py --operation veo --prompt "Bring to life" --input-image ./photo.png

Environment:
    GEMINI_API_KEY - Required API key from Google AI Studio
"""

import argparse
import sys
import os
import json
import time
from pathlib import Path
from typing import Optional, List, Dict, Any
from dataclasses import dataclass

# ---------- Configuration ----------
@dataclass
class Config:
    """Central configuration."""
    # Models
    default_image_model: str = "gemini-2.5-flash-image"
    default_veo_model: str = "veo-3.0-generate-001"

    # Veo settings
    veo_poll_seconds: int = 8
    veo_max_wait_seconds: int = 600  # 10 minutes max

    # File naming
    image_prefix: str = "banana"
    video_prefix: str = "veo"

config = Config()

# ---------- Google GenAI Setup ----------
try:
    from google import genai
    from google.genai import types as gtypes
    GENAI_AVAILABLE = True
except ImportError:
    GENAI_AVAILABLE = False
    print("Error: google-genai not installed. Run: pip install google-genai", file=sys.stderr)


def get_client(api_key: Optional[str] = None) -> "genai.Client":
    """Get authenticated Gemini client."""
    key = api_key or os.environ.get("GEMINI_API_KEY")
    if not key:
        raise ValueError("GEMINI_API_KEY environment variable not set")
    return genai.Client(api_key=key)


def timestamp_filename(prefix: str, ext: str, index: Optional[int] = None) -> str:
    """Generate timestamped filename."""
    ts = time.strftime("%Y%m%d_%H%M%S")
    ms = int((time.time() % 1) * 1000)
    idx_str = f"_{index:02d}" if index is not None else ""
    return f"{prefix}_{ts}_{ms:03d}{idx_str}{ext}"


# ---------- Image Generation (Nano Banana) ----------
def banana_generate(
    prompt: str,
    output_dir: str = ".",
    count: int = 1,
    model: str = None,
    input_image: Optional[str] = None,
    api_key: Optional[str] = None
) -> Dict[str, Any]:
    """
    Generate images using Gemini's image generation (Nano Banana).

    Args:
        prompt: Creative description for image generation
        output_dir: Directory to save generated images
        count: Number of images to generate
        model: Model ID (default: gemini-2.5-flash-image)
        input_image: Optional input image for transformation
        api_key: Optional API key override

    Returns:
        dict with success status, paths, and metadata
    """
    if not GENAI_AVAILABLE:
        return {"ok": False, "error": "google-genai not installed", "paths": []}

    model = model or config.default_image_model
    out_dir = Path(output_dir).expanduser()
    out_dir.mkdir(parents=True, exist_ok=True)

    try:
        client = get_client(api_key)

        # Build content parts
        parts = [gtypes.Part.from_text(text=prompt)]

        # Add input image if provided
        if input_image:
            img_path = Path(input_image).expanduser()
            if img_path.exists():
                with open(img_path, "rb") as f:
                    img_data = f.read()
                # Guess mime type
                ext = img_path.suffix.lower()
                mime = "image/png" if ext == ".png" else "image/jpeg"
                parts.append(gtypes.Part.from_bytes(data=img_data, mime_type=mime))

        contents = [gtypes.Content(role="user", parts=parts)]
        gen_config = gtypes.GenerateContentConfig(response_modalities=["IMAGE", "TEXT"])

        # Generate
        saved = []
        texts = []

        response = client.models.generate_content(
            model=model,
            contents=contents,
            config=gen_config
        )

        for part in response.candidates[0].content.parts:
            if hasattr(part, 'inline_data') and part.inline_data and part.inline_data.data:
                fpath = out_dir / timestamp_filename(config.image_prefix, ".png", len(saved))
                with open(fpath, "wb") as f:
                    f.write(part.inline_data.data)
                saved.append(str(fpath))
                if len(saved) >= count:
                    break
            elif hasattr(part, 'text') and part.text:
                texts.append(part.text)

        return {
            "ok": True,
            "paths": saved,
            "count": len(saved),
            "model": model,
            "prompt": prompt,
            "text": " ".join(texts).strip() if texts else None,
            "output_dir": str(out_dir)
        }

    except Exception as e:
        return {
            "ok": False,
            "error": str(e),
            "paths": [],
            "model": model
        }


# ---------- Video Generation (Veo 3) ----------
def veo_generate(
    prompt: str,
    output_dir: str = ".",
    aspect_ratio: str = "16:9",
    resolution: Optional[str] = None,
    negative_prompt: str = "",
    model: str = None,
    seed: Optional[int] = None,
    input_image: Optional[str] = None,
    api_key: Optional[str] = None,
    poll_interval: int = None,
    max_wait: int = None
) -> Dict[str, Any]:
    """
    Generate video using Veo 3.

    Args:
        prompt: Animation/motion description
        output_dir: Directory to save video
        aspect_ratio: "16:9" or "9:16"
        resolution: Optional resolution (e.g., "720p", "1080p")
        negative_prompt: What to avoid in video
        model: Veo model ID
        seed: Random seed for reproducibility
        input_image: Optional image to animate (image-to-video)
        api_key: Optional API key override
        poll_interval: Seconds between status checks
        max_wait: Maximum seconds to wait

    Returns:
        dict with success status, paths, and metadata
    """
    if not GENAI_AVAILABLE:
        return {"ok": False, "error": "google-genai not installed", "paths": []}

    # Import requests for video download
    try:
        import requests
    except ImportError:
        return {"ok": False, "error": "requests library not installed", "paths": []}

    model = model or config.default_veo_model
    poll_interval = poll_interval or config.veo_poll_seconds
    max_wait = max_wait or config.veo_max_wait_seconds
    out_dir = Path(output_dir).expanduser()
    out_dir.mkdir(parents=True, exist_ok=True)

    # Get API key for authenticated download
    key = api_key or os.environ.get("GEMINI_API_KEY")
    if not key:
        return {"ok": False, "error": "GEMINI_API_KEY not set", "paths": []}

    try:
        client = get_client(api_key)

        # Prepare image if provided (image-to-video)
        image_obj = None
        if input_image:
            img_path = Path(input_image).expanduser()
            if img_path.exists():
                with open(img_path, "rb") as f:
                    img_data = f.read()
                ext = img_path.suffix.lower()
                mime = "image/png" if ext == ".png" else "image/jpeg"
                image_obj = gtypes.Image(image_bytes=img_data, mime_type=mime)

        # Build video generation config
        veo_config = gtypes.GenerateVideosConfig(
            negative_prompt=negative_prompt if negative_prompt else None,
            aspect_ratio=aspect_ratio,
            resolution=resolution,
            seed=seed
        )

        print(f"Starting Veo video generation...", file=sys.stderr)
        print(f"  Model: {model}", file=sys.stderr)
        print(f"  Prompt: {prompt[:50]}...", file=sys.stderr)
        if input_image:
            print(f"  Input image: {input_image}", file=sys.stderr)

        # Start video generation (returns an operation to poll)
        operation = client.models.generate_videos(
            model=model,
            prompt=prompt,
            image=image_obj,
            config=veo_config
        )

        # Poll for completion
        print(f"  Polling for completion (max {max_wait}s)...", file=sys.stderr)
        waited = 0
        while not operation.done:
            if waited >= max_wait:
                return {
                    "ok": False,
                    "error": f"Timeout after {max_wait}s",
                    "paths": [],
                    "model": model
                }
            time.sleep(poll_interval)
            waited += poll_interval
            operation = client.operations.get(operation)
            print(f"    Status check at {waited}s...", file=sys.stderr)

        # Extract videos from response
        videos = getattr(operation.response, "generated_videos", []) or []
        if not videos:
            return {
                "ok": False,
                "error": "No videos in response",
                "paths": [],
                "model": model
            }

        # Download and save videos (requires authenticated request)
        saved = []
        for idx, gv in enumerate(videos):
            fpath = out_dir / timestamp_filename(config.video_prefix, ".mp4", idx)

            # Get video URI and download with API key auth
            video_uri = gv.video.uri
            download_url = f"{video_uri}&key={key}"

            print(f"  Downloading video {idx}...", file=sys.stderr)
            resp = requests.get(download_url)

            if resp.status_code == 200:
                with open(fpath, "wb") as f:
                    f.write(resp.content)
                saved.append(str(fpath))
                print(f"  Saved: {fpath} ({len(resp.content)} bytes)", file=sys.stderr)
            else:
                print(f"  Download failed: HTTP {resp.status_code}", file=sys.stderr)

        if not saved:
            return {
                "ok": False,
                "error": "Failed to download generated videos",
                "paths": [],
                "model": model
            }

        return {
            "ok": True,
            "paths": saved,
            "count": len(saved),
            "model": model,
            "prompt": prompt,
            "aspect_ratio": aspect_ratio,
            "resolution": resolution,
            "seconds_waited": waited,
            "input_image": input_image,
            "output_dir": str(out_dir)
        }

    except Exception as e:
        return {
            "ok": False,
            "error": str(e),
            "paths": [],
            "model": model
        }


# ---------- CLI Interface ----------
def main():
    parser = argparse.ArgumentParser(
        description="Gemini Vision - Generate images and videos with AI",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Generate an image
  python gemini_vision.py -o banana -p "A sunset over mountains"

  # Transform an existing image
  python gemini_vision.py -o banana -p "Make it look like a painting" -i photo.jpg

  # Generate a video
  python gemini_vision.py -o veo -p "Ocean waves rolling onto beach"

  # Animate an image (image-to-video)
  python gemini_vision.py -o veo -p "Bring this scene to life" -i photo.png
        """
    )

    parser.add_argument(
        "--operation", "-o",
        choices=["banana", "veo"],
        required=True,
        help="Operation: banana (image gen) or veo (video gen)"
    )

    parser.add_argument(
        "--prompt", "-p",
        required=True,
        help="Generation prompt describing desired output"
    )

    parser.add_argument(
        "--output-dir", "-d",
        default=".",
        help="Output directory for generated files (default: current dir)"
    )

    parser.add_argument(
        "--input-image", "-i",
        help="Input image for transformation (banana) or animation (veo)"
    )

    parser.add_argument(
        "--count", "-n",
        type=int,
        default=1,
        help="Number of images to generate (banana only, default: 1)"
    )

    parser.add_argument(
        "--model", "-m",
        help="Model ID override"
    )

    parser.add_argument(
        "--aspect-ratio", "-a",
        default="16:9",
        choices=["16:9", "9:16"],
        help="Video aspect ratio (veo only, default: 16:9)"
    )

    parser.add_argument(
        "--resolution", "-r",
        help="Video resolution (veo only, e.g., 720p, 1080p)"
    )

    parser.add_argument(
        "--negative-prompt",
        default="",
        help="What to avoid in output (veo only)"
    )

    parser.add_argument(
        "--seed",
        type=int,
        help="Random seed for reproducibility"
    )

    parser.add_argument(
        "--api-key",
        help="Gemini API key (default: GEMINI_API_KEY env var)"
    )

    parser.add_argument(
        "--json",
        action="store_true",
        help="Output results as JSON"
    )

    parser.add_argument(
        "--open",
        action="store_true",
        help="Open generated file after creation (macOS)"
    )

    args = parser.parse_args()

    # Execute operation
    if args.operation == "banana":
        result = banana_generate(
            prompt=args.prompt,
            output_dir=args.output_dir,
            count=args.count,
            model=args.model,
            input_image=args.input_image,
            api_key=args.api_key
        )

    elif args.operation == "veo":
        result = veo_generate(
            prompt=args.prompt,
            output_dir=args.output_dir,
            aspect_ratio=args.aspect_ratio,
            resolution=args.resolution,
            negative_prompt=args.negative_prompt,
            model=args.model,
            seed=args.seed,
            input_image=args.input_image,
            api_key=args.api_key
        )

    # Output results
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        if result.get("ok"):
            print("Success!")
            if result.get("paths"):
                print("Generated files:")
                for p in result["paths"]:
                    print(f"  {p}")

                # Open first file if requested
                if args.open and result["paths"]:
                    import subprocess
                    subprocess.run(["open", result["paths"][0]])

            if result.get("text"):
                print(f"Response: {result['text']}")
        else:
            print(f"Error: {result.get('error', 'Unknown error')}", file=sys.stderr)
            sys.exit(1)


if __name__ == "__main__":
    main()

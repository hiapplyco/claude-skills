# Gemini Vision Models Reference

## Image Generation Models (Nano Banana)

| Model ID | Status | Description | Token Limits |
|----------|--------|-------------|--------------|
| `gemini-2.5-flash-image` | **Recommended** | Best for blending, character consistency, targeted edits | 65K in / 32K out |
| `gemini-3-pro-image-preview` | Preview | Newest model, multimodal understanding | 65K in / 32K out |
| `gemini-2.0-flash-preview-image-generation` | Legacy | Earlier preview model | 32K in / 8K out |

### Nano Banana Capabilities
- Text-to-image generation
- Image blending and composition
- Character consistency across generations
- Targeted edits (pose changes, object removal)
- Style transfer and transformation
- World knowledge integration

### Pricing
- $0.039 per generated image (as of Dec 2025)

---

## Video Generation Models (Veo)

| Model ID | Status | Description |
|----------|--------|-------------|
| `veo-3.0-generate-001` | **Current** | Full Veo 3 capabilities |
| `veo-3.1-generate-001` | Preview | Latest Veo iteration |

### Veo Capabilities
- Image-to-video generation
- Text-to-video generation
- Aspect ratios: 16:9 (landscape), 9:16 (portrait/shorts)
- Resolution options: 720p, 1080p
- Negative prompts for content avoidance
- Seed for reproducibility

### Veo Limits
- Up to 5 videos/day on consumer tiers
- Maximum runtime: ~15 minutes polling
- Videos typically 4-8 seconds

---

## API Requirements

### Environment Variables
```bash
export GEMINI_API_KEY="your-api-key"
```

### Python SDK
```bash
pip install google-genai
```

---

## Gemini CLI Commands Reference

### Vision Extension Commands

| Command | Description |
|---------|-------------|
| `/vision:devices` | List available cameras |
| `/vision:start` | Open camera stream |
| `/vision:status` | Check camera state |
| `/vision:capture` | Capture single frame |
| `/vision:burst` | Capture multiple frames |
| `/vision:stop` | Release camera |
| `/vision:banana` | Generate AI image |
| `/vision:veo` | Generate AI video |
| `/vision:asl` | ASL interpretation mode |

### Banana Parameters
```
/vision:banana
  prompt="..."           # Required: generation prompt
  n=1                    # Number of images
  out_dir="."            # Output directory
  model=gemini-2.5-flash-image
  format=png|jpg
  input_paths=[...]      # Optional input images
```

### Veo Parameters
```
/vision:veo
  prompt="..."           # Required: animation prompt
  banana_prompt="..."    # Optional: separate image prompt
  veo_prompt="..."       # Optional: separate video prompt
  negative_prompt=""     # What to avoid
  out_dir="."
  aspect_ratio=16:9|9:16
  resolution=1080p
  seed=12345
  banana_model=gemini-2.5-flash-image
  veo_model=veo-3.0-generate-001
```

---

## Prompt Engineering Tips

### For Image Generation (Banana)
- Be specific about style: "oil painting", "3D render", "anime style"
- Include lighting: "golden hour", "dramatic shadows", "soft diffused light"
- Mention composition: "close-up portrait", "wide landscape shot"
- Add quality modifiers: "highly detailed", "4K", "professional"

### For Video Generation (Veo)
- Describe motion: "slowly panning", "camera dolly forward", "gentle zoom"
- Specify duration feel: "smooth transition", "quick cuts"
- Include atmosphere: "peaceful", "energetic", "mysterious"
- Use negative prompts for unwanted elements

### Example Prompts

**Banana - Portrait:**
```
"Professional headshot portrait, soft studio lighting,
shallow depth of field, neutral background,
high detail, photorealistic"
```

**Banana - Style Transfer:**
```
"Transform into Studio Ghibli animation style,
soft watercolor textures, whimsical atmosphere,
warm color palette"
```

**Veo - Nature:**
```
"Calm ocean waves rolling onto beach, golden hour lighting,
camera slowly panning right, peaceful atmosphere"
```

**Veo - Action:**
```
"Dynamic camera following subject, motion blur effects,
energetic movement, cinematic quality"
```

---

## Troubleshooting

| Issue | Solution |
|-------|----------|
| "Model not found" | Check model ID spelling, try default model |
| "Rate limited" | Wait and retry, check quota |
| "Camera permission denied" | Grant terminal camera access in System Settings |
| "Generation timeout" | Simplify prompt, try smaller output |
| "No output files" | Check output directory permissions |

---

## Output File Naming

Generated files follow this pattern:
- Images: `banana_YYYYMMDD_HHMMSS_###.{png|jpg}`
- Videos: `veo_YYYYMMDD_HHMMSS_###.mp4`
- Captures: `frame_YYYYMMDD_HHMMSS.{png|jpg}`

# Claude Skills Collection

A curated collection of custom skills for [Claude Code](https://docs.anthropic.com/en/docs/claude-code), Anthropic's official CLI for Claude.

## Skills

| Skill | Description |
|-------|-------------|
| [gemini-deep-research](skills/gemini-deep-research/) | Build autonomous research agents using Google's Gemini Deep Research API |
| [gemini-vision](skills/gemini-vision/) | Generate images and videos using Gemini CLI (Nano Banana, Veo 3) |
| [gemini-codebase-analysis](skills/gemini-codebase-analysis/) | Analyze entire codebases with Gemini's 1M+ token context |

## Installation

### Quick Install (Single Skill)

Copy a skill directly to your Claude skills directory:

```bash
cp -R skills/gemini-vision ~/.claude/skills/
```

### Install All Skills

```bash
cp -R skills/* ~/.claude/skills/
```

### Verify Installation

After installation, skills appear in Claude Code's available skills list. Invoke them naturally in conversation or check with `/help`.

## Skill Structure

Each skill follows the standard Claude Code skill format:

```
skill-name/
├── SKILL.md          # Main skill definition and instructions
├── REFERENCE.md      # Optional: Additional documentation
└── scripts/          # Optional: Supporting scripts
    └── *.py
```

## Requirements

Most skills in this collection require:

- **Gemini API Key**: Get one from [Google AI Studio](https://aistudio.google.com/apikey)
- **Python 3.10+**: For running supporting scripts
- **google-genai SDK**: `pip install google-genai`

Set your API key:
```bash
export GEMINI_API_KEY="your-api-key"
```

## Skill Details

### gemini-deep-research

Build autonomous research agents using the Gemini Interactions API. Features:
- Long-running async research tasks
- Streaming with reconnection support
- Multi-turn research conversations
- File-enhanced research with document context

### gemini-vision

Generate AI images and videos via Gemini CLI:
- **Nano Banana** (gemini-2.5-flash-image) - Text-to-image generation
- **Veo 3** (veo-3.0-generate-001) - Image-to-video generation
- Webcam capture and transformation

Requires Gemini CLI with vision extension:
```bash
gemini extensions install vision
```

### gemini-codebase-analysis

Analyze entire codebases using Gemini 2.5 Pro's massive context window:
- Architecture analysis
- Security audits
- Performance review
- Code quality assessment
- Developer onboarding guides

## Creating Your Own Skills

Skills are markdown files that instruct Claude Code how to perform specific tasks. See the [Claude Code documentation](https://docs.anthropic.com/en/docs/claude-code/skills) for the full skill specification.

Basic skill structure:

```markdown
---
name: my-skill
description: Brief description for skill matching
---

# Skill Title

Instructions for Claude on when and how to use this skill...
```

## Contributing

1. Fork this repository
2. Create your skill in `skills/your-skill-name/`
3. Include a `SKILL.md` with frontmatter (name, description)
4. Add any supporting scripts in a `scripts/` subdirectory
5. Submit a pull request

## License

MIT License - see [LICENSE](LICENSE) for details.

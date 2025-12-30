#!/usr/bin/env python3
"""
Gemini Codebase Analyzer
Leverages Gemini 2.5 Pro's 1M+ token context window for comprehensive repository analysis.
Passes results back to Claude Code for user interaction.
"""

import os
import sys
import json
import argparse
import fnmatch
from pathlib import Path
from typing import List, Set, Optional, Dict, Any
from dataclasses import dataclass, field
from datetime import datetime

try:
    from google import genai
    from google.genai import types
except ImportError:
    print("Error: google-genai package not installed.")
    print("Install with: pip install google-genai")
    sys.exit(1)


# ============================================================================
# Configuration
# ============================================================================

@dataclass
class AnalyzerConfig:
    """Configuration for the codebase analyzer."""
    # Model settings - Gemini 2.5 Pro has 1M+ token context
    model: str = "gemini-2.5-pro"
    max_output_tokens: int = 65536
    temperature: float = 0.7

    # File collection settings
    max_file_size_kb: int = 500  # Skip files larger than this
    max_total_size_mb: int = 50  # Max total context size

    # Default exclusions (always excluded)
    default_exclusions: List[str] = field(default_factory=lambda: [
        # Version control
        ".git", ".svn", ".hg",
        # Dependencies
        "node_modules", "vendor", "venv", ".venv", "env",
        "__pycache__", ".pytest_cache", ".mypy_cache",
        "packages", ".pub-cache", "Pods",
        # Build outputs
        "dist", "build", "out", "target", ".next", ".nuxt",
        "*.min.js", "*.min.css", "*.bundle.js",
        # IDE/Editor
        ".idea", ".vscode", "*.swp", "*.swo",
        # Binary/Media files
        "*.png", "*.jpg", "*.jpeg", "*.gif", "*.ico", "*.svg",
        "*.mp3", "*.mp4", "*.wav", "*.avi", "*.mov",
        "*.pdf", "*.doc", "*.docx", "*.xls", "*.xlsx",
        "*.zip", "*.tar", "*.gz", "*.rar", "*.7z",
        "*.exe", "*.dll", "*.so", "*.dylib",
        "*.pyc", "*.pyo", "*.class", "*.o", "*.obj",
        # Lock files (large, not useful for analysis)
        "package-lock.json", "yarn.lock", "pnpm-lock.yaml",
        "Cargo.lock", "poetry.lock", "Gemfile.lock",
        # Data files
        "*.sqlite", "*.db", "*.csv", "*.parquet",
        # Misc
        ".DS_Store", "Thumbs.db", "*.log",
        ".env", ".env.*", "*.pem", "*.key",
    ])

    # File extensions to include (if empty, include all text files)
    include_extensions: List[str] = field(default_factory=lambda: [
        # Code
        ".py", ".js", ".ts", ".jsx", ".tsx", ".mjs", ".cjs",
        ".java", ".kt", ".scala", ".go", ".rs", ".c", ".cpp", ".h", ".hpp",
        ".cs", ".fs", ".rb", ".php", ".swift", ".m", ".mm",
        ".lua", ".r", ".R", ".jl", ".ex", ".exs", ".erl", ".hrl",
        ".hs", ".ml", ".mli", ".clj", ".cljs", ".lisp", ".el",
        ".dart", ".v", ".sv", ".vhd", ".vhdl",
        # Web
        ".html", ".htm", ".css", ".scss", ".sass", ".less",
        ".vue", ".svelte", ".astro",
        # Config/Data
        ".json", ".yaml", ".yml", ".toml", ".ini", ".cfg",
        ".xml", ".plist", ".properties",
        # Shell/Scripts
        ".sh", ".bash", ".zsh", ".fish", ".ps1", ".bat", ".cmd",
        # Documentation
        ".md", ".mdx", ".rst", ".txt", ".adoc",
        # Database
        ".sql", ".prisma", ".graphql", ".gql",
        # DevOps
        ".dockerfile", ".tf", ".hcl",
        # Other
        ".proto", ".thrift", ".avsc",
        "Makefile", "Dockerfile", "Jenkinsfile", "Vagrantfile",
        ".gitignore", ".dockerignore", ".eslintrc", ".prettierrc",
    ])


# ============================================================================
# File Collection
# ============================================================================

class FileCollector:
    """Collects files from a repository respecting exclusions."""

    def __init__(self, config: AnalyzerConfig):
        self.config = config
        self.exclusion_patterns: Set[str] = set(config.default_exclusions)
        self.include_extensions: Set[str] = set(config.include_extensions)

    def load_gitignore(self, repo_path: Path) -> None:
        """Load patterns from .gitignore if present."""
        gitignore_path = repo_path / ".gitignore"
        if gitignore_path.exists():
            with open(gitignore_path, 'r', encoding='utf-8', errors='ignore') as f:
                for line in f:
                    line = line.strip()
                    if line and not line.startswith('#'):
                        self.exclusion_patterns.add(line)

    def should_exclude(self, path: Path, repo_path: Path) -> bool:
        """Check if a path should be excluded."""
        rel_path = str(path.relative_to(repo_path))
        name = path.name

        for pattern in self.exclusion_patterns:
            # Check against full relative path
            if fnmatch.fnmatch(rel_path, pattern):
                return True
            if fnmatch.fnmatch(rel_path, f"*/{pattern}"):
                return True
            # Check against filename only
            if fnmatch.fnmatch(name, pattern):
                return True
            # Check if any parent directory matches
            for parent in path.relative_to(repo_path).parents:
                if fnmatch.fnmatch(str(parent), pattern):
                    return True
                if str(parent) == pattern:
                    return True
        return False

    def should_include_file(self, path: Path) -> bool:
        """Check if a file should be included based on extension."""
        if not self.include_extensions:
            return True  # Include all if no filter

        name = path.name
        suffix = path.suffix.lower()

        # Check exact name matches (Makefile, Dockerfile, etc.)
        if name in self.include_extensions:
            return True

        # Check extension
        return suffix in self.include_extensions

    def is_text_file(self, path: Path) -> bool:
        """Quick check if file appears to be text."""
        try:
            with open(path, 'rb') as f:
                chunk = f.read(8192)
                # Check for null bytes (binary indicator)
                if b'\x00' in chunk:
                    return False
                # Try to decode as UTF-8
                try:
                    chunk.decode('utf-8')
                    return True
                except UnicodeDecodeError:
                    return False
        except Exception:
            return False

    def collect_files(self, repo_path: Path) -> List[Dict[str, Any]]:
        """Collect all relevant files from the repository."""
        self.load_gitignore(repo_path)

        files = []
        total_size = 0
        max_total_bytes = self.config.max_total_size_mb * 1024 * 1024
        max_file_bytes = self.config.max_file_size_kb * 1024

        for path in sorted(repo_path.rglob("*")):
            if not path.is_file():
                continue

            if self.should_exclude(path, repo_path):
                continue

            if not self.should_include_file(path):
                continue

            # Check file size
            try:
                size = path.stat().st_size
                if size > max_file_bytes:
                    continue
                if total_size + size > max_total_bytes:
                    print(f"Warning: Reached size limit ({self.config.max_total_size_mb}MB), stopping collection")
                    break
            except Exception:
                continue

            # Verify it's a text file
            if not self.is_text_file(path):
                continue

            # Read content
            try:
                with open(path, 'r', encoding='utf-8', errors='ignore') as f:
                    content = f.read()

                rel_path = str(path.relative_to(repo_path))
                files.append({
                    "path": rel_path,
                    "content": content,
                    "size": size,
                    "extension": path.suffix
                })
                total_size += size

            except Exception as e:
                print(f"Warning: Could not read {path}: {e}")
                continue

        return files


# ============================================================================
# Context Builder
# ============================================================================

class ContextBuilder:
    """Builds the context string for Gemini."""

    @staticmethod
    def build_file_tree(files: List[Dict[str, Any]]) -> str:
        """Build a visual file tree from collected files."""
        paths = sorted([f["path"] for f in files])

        tree_lines = ["```", "Repository Structure:", ""]

        for path in paths:
            parts = path.split("/")
            indent = "  " * (len(parts) - 1)
            tree_lines.append(f"{indent}{parts[-1]}")

        tree_lines.append("```")
        return "\n".join(tree_lines)

    @staticmethod
    def build_file_contents(files: List[Dict[str, Any]]) -> str:
        """Build formatted file contents."""
        sections = []

        for f in files:
            path = f["path"]
            content = f["content"]
            ext = f["extension"].lstrip(".") if f["extension"] else ""

            section = f"""
## File: `{path}`

```{ext}
{content}
```
"""
            sections.append(section)

        return "\n".join(sections)

    @staticmethod
    def build_context(files: List[Dict[str, Any]], repo_path: str) -> str:
        """Build the complete context for Gemini."""
        file_tree = ContextBuilder.build_file_tree(files)
        file_contents = ContextBuilder.build_file_contents(files)

        total_files = len(files)
        total_size = sum(f["size"] for f in files)
        extensions = set(f["extension"] for f in files if f["extension"])

        context = f"""# Repository Analysis Context

## Repository Information
- **Path:** {repo_path}
- **Total Files:** {total_files}
- **Total Size:** {total_size / 1024:.1f} KB
- **File Types:** {", ".join(sorted(extensions)) if extensions else "various"}
- **Analysis Date:** {datetime.now().isoformat()}

{file_tree}

---

# File Contents

{file_contents}
"""
        return context


# ============================================================================
# Gemini Analyzer
# ============================================================================

class GeminiCodebaseAnalyzer:
    """Main analyzer class using Gemini 2.5 Pro for codebase analysis."""

    SYSTEM_PROMPT = """You are an expert software architect and code analyst. You have been given the complete contents of a code repository.

Your role is to:
1. Understand the codebase structure, architecture, and patterns
2. Answer technical questions about the code
3. Identify potential issues, improvements, or concerns
4. Explain how different parts of the code interact
5. Provide actionable insights and recommendations

When analyzing code:
- Be specific and reference actual file paths and line numbers when possible
- Explain your reasoning
- Consider best practices and industry standards
- Note any security concerns, performance issues, or code smells
- Identify patterns, anti-patterns, and architectural decisions

Format your responses clearly with:
- Headers for different sections
- Code blocks for code references
- Bullet points for lists
- Tables where appropriate

You have access to the ENTIRE codebase, so you can trace dependencies, understand data flow, and see the complete picture."""

    def __init__(self, config: Optional[AnalyzerConfig] = None):
        self.config = config or AnalyzerConfig()
        self.client = genai.Client()
        self.collector = FileCollector(self.config)

    def analyze(self, repo_path: str, query: str,
                additional_context: Optional[str] = None) -> str:
        """Analyze the repository with the given query."""

        repo_path = Path(repo_path).resolve()

        if not repo_path.exists():
            raise ValueError(f"Repository path does not exist: {repo_path}")

        # Collect files
        print(f"Collecting files from: {repo_path}")
        files = self.collector.collect_files(repo_path)

        if not files:
            raise ValueError("No files collected from repository")

        print(f"Collected {len(files)} files")

        # Build context
        print("Building context...")
        context = ContextBuilder.build_context(files, str(repo_path))

        # Estimate tokens (rough: 4 chars per token)
        estimated_tokens = len(context) // 4
        print(f"Estimated context size: ~{estimated_tokens:,} tokens")

        # Build the full prompt
        full_prompt = f"""{context}

---

# Analysis Request

{query}
"""

        if additional_context:
            full_prompt += f"\n\n## Additional Context\n\n{additional_context}"

        # Call Gemini 2.5 Pro
        print(f"Sending to Gemini ({self.config.model})...")

        response = self.client.models.generate_content(
            model=self.config.model,
            contents=full_prompt,
            config=types.GenerateContentConfig(
                system_instruction=self.SYSTEM_PROMPT,
                max_output_tokens=self.config.max_output_tokens,
                temperature=self.config.temperature,
            )
        )

        return response.text


# ============================================================================
# Analysis Templates
# ============================================================================

ANALYSIS_TEMPLATES = {
    "architecture": """Provide a comprehensive architectural analysis of this codebase:

1. **Overall Architecture**
   - What architectural pattern(s) does this codebase follow? (MVC, microservices, monolith, etc.)
   - What are the main layers/modules and their responsibilities?
   - How is the code organized?

2. **Key Components**
   - What are the core components/services?
   - How do they interact with each other?
   - What are the entry points?

3. **Data Flow**
   - How does data flow through the application?
   - What are the main data models?
   - How is state managed?

4. **Dependencies**
   - What external dependencies are used?
   - Are there any concerning dependencies?

5. **Strengths and Weaknesses**
   - What architectural decisions are well-made?
   - What could be improved?

6. **Recommendations**
   - Specific suggestions for architectural improvements""",

    "security": """Perform a security analysis of this codebase:

1. **Authentication & Authorization**
   - How is authentication implemented?
   - How are permissions/roles handled?
   - Any issues with session management?

2. **Input Validation**
   - Is user input properly validated?
   - Are there potential injection vulnerabilities (SQL, XSS, command)?

3. **Data Protection**
   - How is sensitive data handled?
   - Are secrets properly managed?
   - Is encryption used appropriately?

4. **API Security**
   - Are APIs properly secured?
   - Rate limiting? CORS policies?

5. **Dependencies**
   - Any known vulnerable dependencies?
   - Are dependencies up to date?

6. **Critical Findings**
   - List any HIGH/CRITICAL security issues found
   - Provide specific remediation steps""",

    "performance": """Analyze the performance characteristics of this codebase:

1. **Algorithmic Complexity**
   - Identify any O(n²) or worse algorithms
   - Database query patterns (N+1 queries?)
   - Inefficient loops or data structures

2. **Resource Usage**
   - Memory allocation patterns
   - File I/O patterns
   - Connection pooling

3. **Caching**
   - What caching strategies are used?
   - Are there missed caching opportunities?

4. **Async/Concurrency**
   - How is async/parallel processing handled?
   - Any potential race conditions or deadlocks?

5. **Database**
   - Query optimization opportunities
   - Index suggestions
   - Connection management

6. **Recommendations**
   - Specific performance improvements with expected impact""",

    "quality": """Assess the code quality of this repository:

1. **Code Organization**
   - Is the code well-structured?
   - Separation of concerns?
   - DRY principle adherence?

2. **Naming & Readability**
   - Are names descriptive and consistent?
   - Is the code self-documenting?
   - Comment quality?

3. **Error Handling**
   - How are errors handled?
   - Are edge cases covered?
   - Logging practices?

4. **Testing**
   - Test coverage assessment
   - Test quality and patterns
   - Missing test scenarios

5. **Code Smells**
   - Long methods/classes
   - Deep nesting
   - Magic numbers/strings
   - Dead code

6. **Technical Debt**
   - Areas with accumulated debt
   - Prioritized refactoring suggestions""",

    "dependencies": """Analyze the dependencies of this codebase:

1. **Dependency Inventory**
   - List all direct dependencies
   - Categorize by purpose (UI, database, testing, etc.)

2. **Version Analysis**
   - Are dependencies reasonably current?
   - Any deprecated packages?

3. **Risk Assessment**
   - Dependencies with known vulnerabilities
   - Unmaintained packages
   - Single-maintainer risk

4. **Redundancy**
   - Multiple packages doing similar things?
   - Opportunities to consolidate?

5. **License Compliance**
   - Identify license types
   - Any licensing conflicts?

6. **Recommendations**
   - Dependencies to update/replace
   - Unused dependencies to remove""",

    "onboarding": """Create a developer onboarding guide for this codebase:

1. **Project Overview**
   - What does this project do?
   - Who is it for?
   - Key features

2. **Architecture Overview**
   - High-level architecture diagram (text-based)
   - Key components and their purposes
   - Data flow

3. **Getting Started**
   - Prerequisites
   - Setup steps
   - Running the project

4. **Key Files & Directories**
   - Most important files to understand first
   - Directory structure explanation

5. **Development Workflow**
   - How to make changes
   - Testing approach
   - Code style conventions

6. **Common Tasks**
   - How to add a new feature
   - How to fix a bug
   - How to add tests""",
}


# ============================================================================
# CLI Interface
# ============================================================================

def main():
    parser = argparse.ArgumentParser(
        description="Analyze a codebase using Gemini 2.5 Pro's large context window (1M+ tokens)",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Analysis Templates:
  --template architecture    Full architectural analysis
  --template security        Security vulnerability assessment
  --template performance     Performance analysis
  --template quality         Code quality assessment
  --template dependencies    Dependency analysis
  --template onboarding      Developer onboarding guide

Examples:
  # Custom query
  python gemini_codebase_analyzer.py /path/to/repo "How does authentication work?"

  # Use a template
  python gemini_codebase_analyzer.py /path/to/repo --template security

  # Save output to file
  python gemini_codebase_analyzer.py /path/to/repo --template architecture -o analysis.md
"""
    )

    parser.add_argument("repo_path", help="Path to the repository to analyze")
    parser.add_argument("query", nargs="?", help="Analysis query/question")
    parser.add_argument("--template", "-t", choices=list(ANALYSIS_TEMPLATES.keys()),
                        help="Use a predefined analysis template")
    parser.add_argument("--output", "-o", help="Save output to file")
    parser.add_argument("--model", "-m", default="gemini-2.5-pro",
                        help="Gemini model to use (default: gemini-2.5-pro)")
    parser.add_argument("--max-size", type=int, default=50,
                        help="Maximum total context size in MB (default: 50)")
    parser.add_argument("--context", "-c", help="Additional context to include")
    parser.add_argument("--json", action="store_true",
                        help="Output as JSON (for programmatic use)")

    args = parser.parse_args()

    # Determine the query
    if args.template:
        query = ANALYSIS_TEMPLATES[args.template]
    elif args.query:
        query = args.query
    else:
        parser.error("Either --template or a query argument is required")

    # Configure analyzer
    config = AnalyzerConfig(
        model=args.model,
        max_total_size_mb=args.max_size
    )

    try:
        analyzer = GeminiCodebaseAnalyzer(config)

        result = analyzer.analyze(
            repo_path=args.repo_path,
            query=query,
            additional_context=args.context
        )

        # Output handling
        if args.json:
            output = json.dumps({
                "success": True,
                "repo_path": args.repo_path,
                "template": args.template,
                "query": query[:200] + "..." if len(query) > 200 else query,
                "analysis": result,
                "timestamp": datetime.now().isoformat()
            }, indent=2)
        else:
            output = result

        if args.output:
            with open(args.output, 'w', encoding='utf-8') as f:
                f.write(output)
            print(f"Analysis saved to: {args.output}")
        else:
            print("\n" + "=" * 80)
            print("ANALYSIS RESULTS")
            print("=" * 80 + "\n")
            print(output)

        return 0

    except Exception as e:
        if args.json:
            print(json.dumps({
                "success": False,
                "error": str(e),
                "timestamp": datetime.now().isoformat()
            }, indent=2))
        else:
            print(f"Error: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())

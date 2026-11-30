"""
Project Scaffold - Create project folder structures and boilerplate files.
"""

import os


PROJECT_TEMPLATES = {
    "python-cli": {
        "desc": "Python CLI application",
        "structure": {
            "src/__init__.py": "",
            "src/main.py": (
                "#!/usr/bin/env python3\n"
                "\n"
                "def main():\n"
                "    pass\n"
                "\n"
                "if __name__ == '__main__':\n"
                "    main()\n"
            ),
            "tests/__init__.py": "",
            "tests/test_main.py": (
                "import pytest\n"
                "\n"
                "def test_placeholder():\n"
                "    assert True\n"
            ),
            "README.md": (
                "# {name}\n"
                "\n"
                "{desc}\n"
                "\n"
                "## Installation\n"
                "\n"
                "```bash\n"
                "pip install -r requirements.txt\n"
                "```\n"
                "\n"
                "## Usage\n"
                "\n"
                "```bash\n"
                "python src/main.py\n"
                "```\n"
            ),
            "requirements.txt": "# Add your dependencies here\n",
            ".gitignore": (
                "__pycache__/\n"
                "*.pyc\n"
                "*.pyo\n"
                ".env\n"
                "venv/\n"
                ".venv/\n"
                "*.egg-info/\n"
                "dist/\n"
                "build/\n"
            ),
            ".env.example": (
                "# Environment variables\n"
                "# Copy to .env and fill in values\n"
                "DEBUG=false\n"
            ),
            "Makefile": (
                "test:\n"
                "\tpytest tests/ -v\n"
                "\n"
                "lint:\n"
                "\tflake8 src/\n"
                "\n"
                "run:\n"
                "\tpython src/main.py\n"
            ),
        }
    },
    "python-api": {
        "desc": "Python Flask/FastAPI REST API",
        "structure": {
            "app/__init__.py": (
                "from flask import Flask\n"
                "\n"
                "def create_app():\n"
                "    app = Flask(__name__)\n"
                "    return app\n"
            ),
            "app/routes.py": (
                "from flask import Blueprint, jsonify\n"
                "\n"
                "bp = Blueprint('api', __name__)\n"
                "\n"
                "@bp.route('/health')\n"
                "def health():\n"
                "    return jsonify({'status': 'ok'})\n"
            ),
            "app/models.py": "# Define your data models here\n",
            "app/config.py": (
                "import os\n"
                "\n"
                "class Config:\n"
                "    SECRET_KEY = os.environ.get('SECRET_KEY', 'dev-key-change-this')\n"
                "    DEBUG = os.environ.get('DEBUG', 'false').lower() == 'true'\n"
            ),
            "tests/__init__.py": "",
            "tests/test_routes.py": (
                "import pytest\n"
                "\n"
                "def test_health(client):\n"
                "    response = client.get('/health')\n"
                "    assert response.status_code == 200\n"
            ),
            "main.py": (
                "from app import create_app\n"
                "\n"
                "app = create_app()\n"
                "\n"
                "if __name__ == '__main__':\n"
                "    app.run(debug=False)\n"
            ),
            "requirements.txt": "flask>=2.0\npython-dotenv\nrequests\npytest\n",
            ".gitignore": "__pycache__/\n*.pyc\n.env\nvenv/\n*.db\n",
            "README.md": (
                "# {name} API\n"
                "\n"
                "## Setup\n"
                "\n"
                "```bash\n"
                "pip install -r requirements.txt\n"
                "cp .env.example .env\n"
                "python main.py\n"
                "```\n"
            ),
            ".env.example": "SECRET_KEY=change-this-in-production\nDEBUG=false\n",
        }
    },
    "security-tool": {
        "desc": "Python security/pentest tool",
        "structure": {
            "src/__init__.py": "",
            "src/scanner.py": (
                '"""Core scanner module."""\n'
                "\n"
                "class Scanner:\n"
                "    def scan(self, target: str) -> dict:\n"
                '        """Scan a target and return findings."""\n'
                "        raise NotImplementedError\n"
            ),
            "src/reporter.py": (
                '"""Report generation."""\n'
                "\n"
                "def generate_report(findings: dict) -> str:\n"
                '    """Generate a human-readable report."""\n'
                "    return str(findings)\n"
            ),
            "src/utils.py": (
                '"""Utility functions."""\n'
                "import re\n"
                "\n"
                "def validate_ip(ip: str) -> bool:\n"
                "    pattern = r'^(?:\\d{1,3}\\.){3}\\d{1,3}$'\n"
                "    return bool(re.match(pattern, ip))\n"
            ),
            "tests/__init__.py": "",
            "tests/test_scanner.py": (
                "import pytest\n"
                "from src.scanner import Scanner\n"
                "\n"
                "def test_scanner_exists():\n"
                "    assert Scanner\n"
            ),
            "main.py": (
                "#!/usr/bin/env python3\n"
                "import argparse\n"
                "\n"
                "from src.reporter import generate_report\n"
                "from src.scanner import Scanner\n"
                "\n"
                "\n"
                "def main():\n"
                "    parser = argparse.ArgumentParser()\n"
                "    parser.add_argument('target', help='Target to scan')\n"
                "    args = parser.parse_args()\n"
                "    scanner = Scanner()\n"
                "    findings = scanner.scan(args.target)\n"
                "    print(generate_report(findings))\n"
                "\n"
                "\n"
                "if __name__ == '__main__':\n"
                "    main()\n"
            ),
            "requirements.txt": "requests\nscapy\nrich\npytest\n",
            ".gitignore": "__pycache__/\n*.pyc\n.env\nvenv/\nlogs/\n*.log\n",
            "README.md": (
                "# {name}\n"
                "\n"
                "⚠ **For authorized testing only.**\n"
                "\n"
                "## Usage\n"
                "\n"
                "```bash\n"
                "pip install -r requirements.txt\n"
                "python main.py <target>\n"
                "```\n"
            ),
        }
    },
    "node-api": {
        "desc": "Node.js Express REST API",
        "structure": {
            "src/index.js": (
                "const express = require('express');\n"
                "const helmet = require('helmet');\n"
                "\n"
                "const app = express();\n"
                "app.use(helmet());\n"
                "app.use(express.json());\n"
                "\n"
                "app.get('/health', (req, res) => res.json({ status: 'ok' }));\n"
                "\n"
                "const PORT = process.env.PORT || 3000;\n"
                "app.listen(PORT, () => console.log(`Running on port ${PORT}`));\n"
            ),
            "src/routes/index.js": (
                "const express = require('express');\n"
                "const router = express.Router();\n"
                "\n"
                "router.get('/', (req, res) => res.json({ message: 'API v1' }));\n"
                "\n"
                "module.exports = router;\n"
            ),
            "tests/index.test.js": (
                "const request = require('supertest');\n"
                "const app = require('../src/index');\n"
                "\n"
                "describe('Health', () => {\n"
                "    test('GET /health returns ok', async () => {\n"
                "        const res = await request(app).get('/health');\n"
                "        expect(res.statusCode).toBe(200);\n"
                "    });\n"
                "});\n"
            ),
            "package.json": (
                "{\n"
                '  "name": "{name}",\n'
                '  "version": "1.0.0",\n'
                '  "scripts": {\n'
                '    "start": "node src/index.js",\n'
                '    "test": "jest",\n'
                '    "dev": "nodemon src/index.js"\n'
                "  },\n"
                '  "dependencies": {\n'
                '    "express": "^4.18.0",\n'
                '    "helmet": "^7.0.0"\n'
                "  },\n"
                '  "devDependencies": {\n'
                '    "jest": "^29.0.0",\n'
                '    "supertest": "^6.0.0"\n'
                "  }\n"
                "}\n"
            ),
            ".gitignore": "node_modules/\n.env\n*.log\ndist/\n",
            "README.md": (
                "# {name}\n"
                "\n"
                "## Setup\n"
                "\n"
                "```bash\n"
                "npm install\n"
                "npm start\n"
                "```\n"
            ),
            ".env.example": "PORT=3000\nNODE_ENV=development\n",
        }
    },
}


class ProjectScaffold:
    def create(self, name: str, project_type: str = "python-cli", output_dir: str = ".") -> str:
        """Create a project scaffold in the given output directory."""
        if not name or not name.strip():
            return "❌ Project name is required."

        ptype = project_type.lower()
        template = PROJECT_TEMPLATES.get(ptype)
        if not template:
            available = list(PROJECT_TEMPLATES.keys())
            return f"❌ Unknown project type '{ptype}'.\nAvailable: {', '.join(available)}"

        project_dir = os.path.join(os.path.abspath(output_dir), name)

        if os.path.exists(project_dir):
            return f"❌ Directory already exists: {project_dir}"

        created_files = []
        try:
            os.makedirs(project_dir)
            for file_path, content in template["structure"].items():
                full_path = os.path.join(project_dir, file_path)
                parent = os.path.dirname(full_path)
                if parent:
                    os.makedirs(parent, exist_ok=True)
                filled = self._fill(content, name, template["desc"])
                with open(full_path, "w") as f:
                    f.write(filled)
                created_files.append(file_path)
        except Exception as e:
            return f"❌ Error creating project: {e}"

        lines = [
            f"✅ Project '{name}' created at: {project_dir}",
            f"Type: {template['desc']}",
            "",
            "Files created:",
        ]
        for fp in created_files:
            lines.append(f"   {fp}")

        lines.append("\nNext steps:")
        lines.append(f"   cd {project_dir}")
        if "python" in ptype:
            lines.append("   pip install -r requirements.txt")
        elif "node" in ptype:
            lines.append("   npm install")

        return "\n".join(lines)

    def list_types(self) -> str:
        lines = ["Available project types:\n"]
        for ptype, data in PROJECT_TEMPLATES.items():
            lines.append(f"  • {ptype}: {data['desc']}")
        return "\n".join(lines)

    @staticmethod
    def _fill(content: str, name: str, desc: str) -> str:
        """Substitute the template placeholders without touching other braces."""
        return content.replace("{name}", name).replace("{desc}", desc)

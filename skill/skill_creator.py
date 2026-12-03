from pydoc import describe

from .skill_bank import SkillBank
from .skill_evaluator import SkillEvaluator

import json  # 导入 json，用于 JSON 序列化与反序列化。
import logging  # 导入 logging，用于按级别输出运行日志。
import shutil  # 导入 shutil，用于目录树和文件的复制、删除。
import tempfile  # 导入 tempfile，用于临时目录与文件管理。
from dataclasses import dataclass  # 从 dataclasses 引入 dataclass，用于数据类和字段定义。
from datetime import datetime, timezone  # 从 datetime 引入 datetime, timezone，用于日期、时间及时区处理。
from pathlib import Path  # 引入 Path，用 / 拼接路径，并用它的方法读写文件或创建目录。
from typing import Optional  # 从 typing 引入 Optional，用于类型标注。


import re  # 导入 re，用于正则表达式匹配与搜索
import yaml  # 导入 yaml，用于 YAML 文件的读写与解析。

import openai  # 导入 openai，用于模型客户端及其异常类型。

logger = logging.getLogger(__name__)  # 获取当前模块的日志记录器。

_SKILL_MD_PROMPT = """\
You are an expert software engineer writing a reusable skill package for an AI agent.

Generate a complete SKILL.md file for the following specification.
The SKILL.md must begin with a YAML frontmatter block (delimited by ---) followed by a Markdown body.

Required frontmatter fields:
  name: {name}          # MUST match exactly
  description: <one-paragraph description>
  version: "1.0.0"
  inputs: <list of input parameter names>
  outputs: <list of output value names>
  tags: <relevant tags>

Required Markdown sections after the frontmatter:
  # <Skill Title>
  ## When to use
  ## Core principles
  ## Recommended tools and libraries
  ## Workflow

Specification:
  Name        : {name}
  Description : {description}
  Purpose     : {purpose}
  Inputs      : {inputs}
  Outputs     : {outputs}
  Needs code  : {needs_code}
  Workflow    : {workflow}

Output ONLY the raw SKILL.md content. No commentary, no markdown fences.
"""

# 根据技能规格生成入口脚本的提示词。
_SCRIPT_PROMPT = """\
You are writing the main implementation script for a reusable AI agent skill.

Skill name        : {name}
Skill description : {description}
Purpose           : {purpose}
Inputs            : {inputs}
Outputs           : {outputs}
Workflow          : {workflow}

Write a Python script `main.py` that implements this skill.
The script must:
1. Accept inputs via command-line arguments (use argparse) OR by being imported as a module.
2. Print or return the outputs in a clear, parseable format.
3. Handle errors gracefully with informative messages.
4. Be self-contained (import only stdlib or common packages).

Output ONLY the raw Python source code. No commentary, no markdown fences.
"""

# 指示模型根据技能接口生成 pytest 测试的提示词。
_TESTS_PROMPT = """\
You are writing pytest unit tests for an AI agent skill.

Skill name        : {name}
Skill description : {description}
Inputs            : {inputs}
Outputs           : {outputs}
Script path       : scripts/main.py (relative to skill root)

Write a pytest test file `tests/test_skill.py` that:
1. Imports or invokes `scripts/main.py` to exercise the skill.
2. Contains at least 2 test functions (test_ prefix).
3. Uses only pytest and stdlib — no external dependencies unless they are
   standard for this type of skill (e.g. pandas for data tasks).
4. Each test must include at least one `assert` statement.
5. Tests must be runnable with `python -m pytest tests/ -v` from the skill root.

Output ONLY the raw Python source code. No commentary, no markdown fences.
"""

# 结合错误输出和现有文件，要求模型返回 JSON 补丁的提示词。
_PATCH_PROMPT = """\
A skill's tests failed. Your job is to fix the skill.

Skill name      : {name}
Test failure    : 
{error_trace}

Current SKILL.md:
{skill_md}

Current scripts/main.py:
{script_content}

Current tests/test_skill.py:
{test_content}

Return a JSON object with exactly these keys (include only the files that need changes):
{{
  "skill_md": "<new SKILL.md content or null>",
  "script": "<new scripts/main.py content or null>",
  "tests": "<new tests/test_skill.py content or null>"
}}

Output ONLY the JSON. No commentary.
"""

class EvalResult:

    passed: bool = False
    error_trace: Optional[str] = None

_FRONTMATTER_RE = re.compile(r"^---\n(.*?)\n---\n", re.DOTALL)
class SkillCreator:
    """
    SkillCreator: responsible for creating and managing skills.
    """

    def __init__(self, skill_bank: SkillBank, evaluator: SkillEvaluator):
        self.skill_bank = skill_bank
        self.evaluator = evaluator

    def create_skill(self, name, description: str, purpose: str, inputs: Optional[list[str]] | None = None, outputs: Optional[list[str]] | None = None, needs_code: bool = False, workflow: str = ""):
        spec = {
            "name": name,
            "description": description,
            "purpose": purpose,
            "inputs": inputs or [],
            "outputs": outputs or [],
            "needs_code": needs_code,
            "workflow": workflow
        }
        logger.info(f"创建skill: {name}, 代码需求: {needs_code}")
        self.dir = self.skill_bank.skill_path(name)
        last_eval: Optional[EvalResult] = None
        print("1")
        for attempt in range(1, 30):
            logger.info(f"尝试创建skill: {name}, 尝试次数: {attempt}")

            if attempt == 1:
                if self.dir.exists():
                    shutil.rmtree(self.dir)
                self.create_folder(spec)

            else: self._patch(spec, last_eval.error_trace)

            last_eval = self.evaluator.evaluate(self.dir)

            if last_eval.passed:
                return f"Skill {name} created successfully. Files are located at {self.dir}"

        return f"Failed to create skill {name} after 30 attempts. Last error: {last_eval.error_trace}"

    def create_folder(self, spec):
        name = spec["name"]
        skill_md = self._llm_generate(_SKILL_MD_PROMPT.format(
            name= name,
            description= spec["description"],
            purpose= spec["purpose"],
            inputs= ",".join(spec["inputs"]) or "none",
            outputs= ",".join(spec["outputs"]) or "none",
            needs_code= spec["needs_code"],
            workflow= spec["workflow"] or "Not specified"
        ))

        self.create_md( skill_md, spec["needs_code"])

        if (spec["needs_code"]):
            script_content = self.llm_generate(_SCRIPT_PROMPT.format(
                name = name,
                description = spec["description"],
                purpose = spec["purpose"],
                inputs = ",".join(spec["inputs"]) or "none",
                outputs = ",".join(spec["outputs"]) or "none",
                workflow = spec["workflow"] or "Not specified",
            ))
            (self.dir / "scripts" / "main.py").write_text(script_content, encoding="utf-8")

            test_content = self.llm_generate(_TESTS_PROMPT.format(
                name = name,
                description = spec["description"],
                inputs = ",".join(spec["inputs"]) or "none",
                outputs = ",".join(spec["outputs"]) or "none",
            ))
            (self.dir / "tests" / "test_skill.py").write_text(test_content, encoding="utf-8")  


   
    def create_md(self, skill_md: str, needs_code: bool):
        match = _FRONTMATTER_RE.match(skill_md)
        if not match:
            raise ValueError("Skill.md must start with a YAML frontmatter delimiter by ---")

        yaml_block, body = match.group(1), match.group(2)

        raw: dict = yaml.safe_load(yaml_block) or {}
        if "name" not in raw:
            raise ValueError("'Skill.md' frontmatter must contain a 'name' field")
        if "description" not in raw:
            raise ValueError("'Skill.md' frontmatter must contain a 'description' field")

        skill_md = self.dir / "SKILL.md"
        skill_content = "\n".join([f"{k}: {v}" for k, v in raw.items()]) + "\n\n" + body
        skill_md.write_text(skill_content, encoding="utf-8")


    def _patch(self, spec, error_trace):
        name = spec["name"]
        skill_md = (self.dir / "SKILL.md").read_text(encoding="utf-8")
        script_content = (self.dir / "scripts" / "main.py").read_text(encoding="utf-8") if spec["needs_code"] else ""
        test_content = (self.dir / "tests" / "test_skill.py").read_text(encoding="utf-8") if spec["needs_code"] else ""

        patch_json = self.llm_generate(_PATCH_PROMPT.format(
            name = name,
            error_trace = error_trace,
            skill_md = skill_md,
            script_content = script_content,
            test_content = test_content
        ))

        try:
            patch = json.loads(patch_json)

        except json.JSONDecodeError as e:
            raise ValueError(f"LLM returned non-JSON patch:{patch_json}")

        if patch.get("skill_md"):
            (self.dir / "SKILL.md").write_text(patch["skill_md"], encoding="utf-8")
        if patch.get("script") and spec["needs_code"]:
            (self.dir / "scripts" / "main.py").write_text(patch["script"], encoding="utf-8")
        if patch.get("tests") and spec["needs_code"]:
            (self.dir / "tests" / "test_skill.py").write_text(patch["tests"], encoding="utf-8")


    def get_client(self):
        if self.client is None:
            self.client =openai.OpenAI(
                api_key = "no_key"
            )

    def llm_generate(self, prompt):
        self.get_client()
        response = self.client.chat.completions.create(
            model = "local",
            messages = [{"role": "user", "content": prompt}]
        )
        return response.choices[0].message.content.strip()
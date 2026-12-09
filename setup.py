from pathlib import Path

from setuptools import find_packages, setup

root = Path(__file__).resolve().parent

setup(
    name="support-assistant",
    version="0.1.0",
    description="面向电商售前与售后的智能客服助手",
    author="尚硅谷（原始对话框架）",
    license="MIT",
    packages=find_packages(include=["support_assistant", "support_assistant.*"]),
    package_data={
        "support_assistant.api": ["templates/*.html"],
        "support_assistant.dialogue_understanding.generator": ["templates/*.jinja2"],
    },
    install_requires=(root / "requirements.txt").read_text(encoding="utf-8").splitlines(),
    python_requires=">=3.10",
    entry_points={"console_scripts": ["support-assistant=support_assistant.cli:main"]},
)

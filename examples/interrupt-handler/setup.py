"""
Setup script for LiveKit Intelligent Interruption Handler
"""

from setuptools import setup, find_packages

with open("README.md", "r", encoding="utf-8") as fh:
    long_description = fh.read()

setup(
    name="livekit-intelligent-interruption-handler",
    version="1.0.0",
    author="SalesCode.ai Challenge Submission",
    description="Intelligent interruption handling for LiveKit agents with filler word filtering",
    long_description=long_description,
    long_description_content_type="text/markdown",
    url="https://github.com/yourusername/livekit-interrupt-handler",
    packages=find_packages(),
    classifiers=[
        "Development Status :: 4 - Beta",
        "Intended Audience :: Developers",
        "Topic :: Software Development :: Libraries :: Python Modules",
        "Programming Language :: Python :: 3",
        "Programming Language :: Python :: 3.9",
        "Programming Language :: Python :: 3.10",
        "Programming Language :: Python :: 3.11",
        "License :: OSI Approved :: Apache Software License",
        "Operating System :: OS Independent",
    ],
    python_requires=">=3.9",
    install_requires=[
        "livekit-agents>=0.8.0",
        "livekit>=0.12.0",
    ],
    extras_require={
        "dev": [
            "pytest>=7.0.0",
            "pytest-asyncio>=0.21.0",
            "pytest-cov>=4.0.0",
            "black>=23.0.0",
            "flake8>=6.0.0",
            "mypy>=1.0.0",
        ],
        "plugins": [
            "livekit-plugins-openai>=0.7.0",
            "livekit-plugins-deepgram>=0.6.0",
            "livekit-plugins-silero>=0.6.0",
        ],
    },
    entry_points={
        "console_scripts": [
            "livekit-intelligent-agent=example_agent:main",
        ],
    },
)
"""
LiveKit Intelligent Interruption Handler Package

This package provides intelligent interruption handling for LiveKit agents,
filtering out filler words while maintaining responsiveness to genuine interruptions.
"""

from .interruption_handler import (
    InterruptionHandler,
    InterruptionConfig,
    InterruptionType
)

from .agent_extension import (
    IntelligentAgentActivity,
    create_intelligent_voice_agent,
    patch_livekit_agent
)

__version__ = "1.0.0"
__author__ = "SalesCode.ai Challenge Submission"

__all__ = [
    'InterruptionHandler',
    'InterruptionConfig',
    'InterruptionType',
    'IntelligentAgentActivity',
    'create_intelligent_voice_agent',
    'patch_livekit_agent'
]
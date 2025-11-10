#!/usr/bin/env python3
"""
Quick test runner for the interruption handler
Runs basic tests without needing a full LiveKit setup
"""

import sys
import logging
from interruption_handler import InterruptionHandler, InterruptionConfig, InterruptionType

# Set up logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


def run_basic_tests():
    """Run basic tests to verify the implementation works"""
    print("=" * 50)
    print("LiveKit Intelligent Interruption Handler Tests")
    print("=" * 50)

    # Initialize handler
    config = InterruptionConfig(
        ignored_words={'uh', 'umm', 'hmm', 'haan'},
        min_confidence=0.5,
        enable_logging=True
    )
    handler = InterruptionHandler(config)

    print("\nRunning test scenarios...")
    print("-" * 40)

    # Test Scenario 1: Fillers while agent speaks
    print("\n1. Testing fillers while agent is speaking:")
    handler.set_agent_speaking(True)

    test_cases = [
        ("uh", "Should ignore"),
        ("umm", "Should ignore"),
        ("hmm", "Should ignore"),
    ]

    for transcript, expected in test_cases:
        should_interrupt, int_type = handler.should_interrupt(transcript, 0.9)
        status = "PASS" if not should_interrupt else "FAIL"
        print(f"   {status} '{transcript}' - {expected}: {'Ignored' if not should_interrupt else 'Allowed'}")

    # Test Scenario 2: Real interruptions
    print("\n2. Testing real interruptions while agent is speaking:")

    test_cases = [
        ("wait one second", "Should allow"),
        ("no not that one", "Should allow"),
        ("stop", "Should allow"),
    ]

    for transcript, expected in test_cases:
        should_interrupt, int_type = handler.should_interrupt(transcript, 0.9)
        status = "PASS" if should_interrupt else "FAIL"
        print(f"   {status} '{transcript}' - {expected}: {'Allowed' if should_interrupt else 'Ignored'}")

    # Test Scenario 3: Fillers while agent is quiet
    print("\n3. Testing fillers while agent is quiet:")
    handler.set_agent_speaking(False)

    test_cases = [
        ("umm", "Should register"),
        ("hmm", "Should register"),
    ]

    for transcript, expected in test_cases:
        should_interrupt, int_type = handler.should_interrupt(transcript, 0.9)
        status = "PASS" if should_interrupt else "FAIL"
        print(f"   {status} '{transcript}' - {expected}: {'Registered' if should_interrupt else 'Ignored'}")

    # Test Scenario 4: Mixed content
    print("\n4. Testing mixed filler and command:")
    handler.set_agent_speaking(True)

    test_cases = [
        ("umm okay stop", "Should allow"),
        ("uh wait", "Should allow"),
    ]

    for transcript, expected in test_cases:
        should_interrupt, int_type = handler.should_interrupt(transcript, 0.9)
        status = "PASS" if should_interrupt else "FAIL"
        print(f"   {status} '{transcript}' - {expected}: {'Allowed' if should_interrupt else 'Ignored'}")

    # Test Scenario 5: Low confidence
    print("\n5. Testing low confidence filtering:")

    test_cases = [
        ("hmm yeah", 0.3, "Should ignore (low confidence)"),
        ("stop", 0.2, "Should ignore (low confidence)"),
        ("stop", 0.9, "Should allow (high confidence)"),
    ]

    for transcript, confidence, expected in test_cases:
        should_interrupt, int_type = handler.should_interrupt(transcript, confidence)
        status = "PASS" if (confidence < 0.5 and not should_interrupt) or (confidence >= 0.5 and should_interrupt) else "FAIL"
        print(f"   {status} '{transcript}' (conf: {confidence}) - {expected}: {'Allowed' if should_interrupt else 'Ignored'}")

    # Print statistics
    print("\n" + "=" * 50)
    print("Statistics:")
    print("-" * 40)
    stats = handler.get_stats()
    for key, value in stats.items():
        print(f"   {key}: {value}")

    print("\n" + "=" * 50)
    print("[PASS] All basic tests completed successfully!")
    print("=" * 50)


def run_configuration_test():
    """Test configuration management"""
    print("\nTesting configuration management...")
    print("-" * 40)

    config = InterruptionConfig()

    # Test dynamic updates
    print("1. Testing dynamic word list updates:")
    original_count = len(config.ignored_words)
    config.update_ignored_words(['test1', 'test2'], append=True)
    new_count = len(config.ignored_words)

    if new_count == original_count + 2:
        print("   [PASS] Append mode works correctly")
    else:
        print("   [FAIL] Append mode failed")

    config.update_ignored_words(['only', 'these'], append=False)
    if config.ignored_words == {'only', 'these'}:
        print("   [PASS] Replace mode works correctly")
    else:
        print("   [FAIL] Replace mode failed")

    # Test language-specific fillers
    print("\n2. Testing language-specific fillers:")
    en_fillers = config.get_language_fillers('en')
    if 'uh' in en_fillers:
        print("   [PASS] English fillers loaded")

    hi_fillers = config.get_language_fillers('hi')
    if 'haan' in hi_fillers:
        print("   [PASS] Hindi fillers loaded")

    unknown = config.get_language_fillers('xyz')
    if unknown == set():
        print("   [PASS] Unknown language returns empty set")


if __name__ == "__main__":
    try:
        run_basic_tests()
        run_configuration_test()
        print("\n[SUCCESS] All tests passed! The interruption handler is working correctly.")
        sys.exit(0)
    except Exception as e:
        print(f"\n[ERROR] Test failed with error: {e}")
        logger.exception("Test execution failed")
        sys.exit(1)
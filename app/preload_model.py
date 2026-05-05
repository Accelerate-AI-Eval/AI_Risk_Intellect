#!/usr/bin/env python3
"""
Pre-load the LLM model to avoid loading delays during job processing.
This should be run at container startup before the worker starts.
"""

import os
import sys
import logging
from pathlib import Path

# Add project root to path
project_root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(project_root))

from app.llm.local_llm import _ensure_loaded

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [PRELOAD] %(levelname)s: %(message)s"
)

logger = logging.getLogger(__name__)

def main():
    """Pre-load the model and tokenizer."""

    # Check if using cloud services - skip local model loading
    use_bedrock = os.getenv("USE_BEDROCK", "false").lower() == "true"
    use_sagemaker = os.getenv("USE_SAGEMAKER", "false").lower() == "true"
    use_openai = os.getenv("USE_OPENAI", "false").lower() == "true"
    use_cisco = os.getenv("USE_CISCO", "false").lower() == "true"

    if use_bedrock:
        logger.info("✅ Using AWS Bedrock - skipping local model pre-loading")
        logger.info(f"   Model: {os.getenv('BEDROCK_MODEL', 'claude-3-5-haiku')}")
        logger.info(f"   Region: {os.getenv('AWS_REGION', 'us-east-1')}")
        return

    if use_sagemaker:
        logger.info("✅ Using SageMaker - skipping local model pre-loading")
        logger.info(f"   Endpoint: {os.getenv('SAGEMAKER_ENDPOINT_NAME', 'not set')}")
        logger.info(f"   Region: {os.getenv('AWS_REGION', 'not set')}")
        return

    if use_openai:
        logger.info("✅ Using OpenAI - skipping local model pre-loading")
        logger.info(f"   Model: {os.getenv('OPENAI_MODEL', 'gpt-5-mini')}")
        return

    if use_cisco:
        logger.info("✅ Using Cisco (HuggingFace Serverless) - skipping local model pre-loading")
        logger.info(f"   Model: {os.getenv('CISCO_MODEL_NAME', 'foundation-sec-8b')}")
        return

    logger.info("Starting local model pre-loading...")

    try:
        # This will download and load the model
        _ensure_loaded()
        logger.info("Model pre-loading completed successfully!")

    except Exception as e:
        logger.error(f"Model pre-loading failed: {e}")
        sys.exit(1)

if __name__ == "__main__":
    main()
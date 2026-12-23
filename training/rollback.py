"""Put the previous model back in use, with its drift reference.

    python -m training.rollback

Restart the scorer and the drift monitor afterwards.
"""

from training.registry import MODEL_NAME, Registry

if __name__ == "__main__":
    removed, restored = Registry().rollback()
    print(f"{MODEL_NAME}/{restored} is in use again, instead of {MODEL_NAME}/{removed}")
    print("Restart the scorer and the drift monitor to use it.")

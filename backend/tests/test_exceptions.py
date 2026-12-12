import unittest

from app.exceptions import (
    OCRProcessingError,
    PermanentError,
    TransientError,
)


class TestOCRExceptions(unittest.TestCase):

    def test_permanent_error_inherits_base_error(self):
        error = PermanentError("API key is invalid")
        self.assertIsInstance(error, OCRProcessingError)

    def test_transient_error_inherits_base_error(self):
        error = TransientError("Temporary network error")
        self.assertIsInstance(error, OCRProcessingError)

    def test_permanent_and_transient_are_distinct(self):
        self.assertFalse(issubclass(PermanentError, TransientError))
        self.assertFalse(issubclass(TransientError, PermanentError))


if __name__ == "__main__":
    unittest.main()

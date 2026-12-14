import os

BASE_DIR = os.path.abspath(os.path.dirname(__file__))


class Config:
    SECRET_KEY = os.environ.get("SECRET_KEY", "change-this-before-deploying")
    DATABASE = os.environ.get("GREENLEAF_DB", os.path.join(BASE_DIR, "instance", "greenleaf.db"))
    MAX_CONTENT_LENGTH = 2 * 1024 * 1024      # CSV uploads up to 2 MB
    CSRF_ENABLED = True

    # shop rules - change here, not all over the code
    NEAR_EXPIRY_DAYS = 15
    SLOW_MOVING_DAYS = 30
    SLOW_MOVING_MAX_UNITS = 2     # sold this many or fewer in the window = slow
    MAX_DISCOUNT = 50             # percent


class TestConfig(Config):
    TESTING = True
    CSRF_ENABLED = False
    SECRET_KEY = "test"

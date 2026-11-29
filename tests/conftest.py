import os
import tempfile

# Train into a throwaway AIMAN_HOME so tests never touch the repo's data/ and models/.
os.environ.setdefault("AIMAN_HOME", tempfile.mkdtemp(prefix="aiman_test_home_"))

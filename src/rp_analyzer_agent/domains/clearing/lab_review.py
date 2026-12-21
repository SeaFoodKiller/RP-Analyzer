"""Local LAB decisions transcribed from independent review, never from a request.

Index by literal manifest SHA-256, then rule ID, then (reviewer, decision).
A changed manifest needs a new review. Remove a row or set WITHDRAWN to
stop dependent interpretation, including on resume.
"""

LAB_REVIEWS: dict[str, dict[str, tuple[str, str]]] = {}

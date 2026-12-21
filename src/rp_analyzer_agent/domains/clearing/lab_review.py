"""Local LAB decisions transcribed from independent review, never from a request.

Index by literal manifest SHA-256, then rule ID, then (reviewer, decision).
A changed manifest needs a new review. Remove a row or set WITHDRAWN to
stop dependent interpretation, including on resume.
"""

LAB_REVIEWS: dict[str, dict[str, tuple[str, str]]] = {
    "bc20ab469f90252ce3b9a481e13dd8cf9161f60d4a16f279573d6d340a46ec2b": {
        key: ("DomainReviewer32", "LAB_REVIEWED")
        for key in ("GU-01", "GU-02", "GU-03", "GU-04", "CCD-01", "CCD-02", "CCD-03", "CCD-04")
    }
}

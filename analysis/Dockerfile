# The image of the analysis: Python with numpy, scipy and matplotlib, each checked by its hash. The code is not in it:
# it comes from the repository, mounted at /repo, so the image only changes with requirements.txt (analysis/run.sh).
# Outside what the CD builds and signs: nothing of this runs in the cluster.
FROM python:3.15.3-alpine3.25@sha256:13776e2caf0d34b5e76aedb7cec8682d4912b694e2cfda15ec7391124c1d211b
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    MPLCONFIGDIR=/tmp/matplotlib
COPY requirements.txt /tmp/
RUN pip install --root-user-action=ignore --disable-pip-version-check --no-cache-dir --require-hashes --only-binary=:all: \
        -r /tmp/requirements.txt \
    && pip uninstall -y --root-user-action=ignore pip
WORKDIR /repo
USER 1000:1000
CMD ["python3", "analysis/check.py"]

"""The RQ worker entry point.

On Windows this must run inside the Docker container (the "worker" service in
docker-compose.yml), NOT natively: RQ's default Worker uses os.fork() and
signal-based job-timeout monitoring, neither fully supported there, and jobs
hang silently, stuck in "started" forever.

Run several worker containers for parallelism (see the README) - SimpleWorker
does not fork internally, so parallelism comes from many worker processes
rather than many child processes per worker.

Never start the worker by typing a queue name or Redis URL on the command line.
Both are read from the code and .env here, because a hand-typed mismatch
against the API produces no error anywhere: messages enqueue fine, the webhook
answers 200, and they sit there forever."""

import logging

from redis import Redis
from rq.worker import SimpleWorker
from rq import Queue

from app.infra.config import get_settings
from app.infra.logging_config import setup_logging

logger = logging.getLogger(__name__)

QUEUE_NAME = "messages"

#: Blasts live on their own queue, and the worker takes it SECOND.
#: RQ drains queues in the order given, so a blast to 500 numbers - paced at
#: more than a second each - can never put itself in front of somebody waiting
#: for an answer to the question they just asked.
BROADCAST_QUEUE_NAME = "broadcasts"

QUEUE_ORDER = [QUEUE_NAME, BROADCAST_QUEUE_NAME]


def main() -> None:
    settings = get_settings()
    setup_logging(settings.log_level)
    conn = Redis.from_url(settings.redis_url)
    # The DB number and queue names are logged because this is where a
    # mismatch is easiest to introduce: the worker listening on a different
    # queue or database than the API, messages piling up with nobody working
    # them, and no error on either side.
    logger.info(
        "Worker starting | queues=%s | redis_db=%s",
        QUEUE_ORDER, conn.connection_pool.connection_kwargs.get("db", 0),
    )
    queues = [Queue(name, connection=conn) for name in QUEUE_ORDER]
    worker = SimpleWorker(queues, connection=conn)
    worker.work()


if __name__ == "__main__":
    main()

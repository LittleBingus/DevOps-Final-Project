import logging
import os
import socket

import redis
from flask import Flask, jsonify, redirect, render_template, request, url_for


def create_app(store=None):
    app = Flask(__name__)
    app.config["MAX_CONTENT_LENGTH"] = 4096
    if store is None:
        store = redis.Redis(
            host=os.environ.get("REDIS_HOST", "localhost"),
            port=int(os.environ.get("REDIS_PORT", "6379")),
            password=os.environ.get("REDIS_PASSWORD"),
            decode_responses=True,
            socket_connect_timeout=1,
            socket_timeout=1,
        )

    @app.get("/healthz")
    def health():
        return jsonify(status="alive"), 200

    @app.get("/ready")
    def ready():
        try:
            store.ping()
        except redis.RedisError:
            app.logger.warning("Redis dependency unavailable")
            return jsonify(status="not ready"), 503
        return jsonify(status="ready"), 200

    @app.errorhandler(redis.RedisError)
    def database_error(error):
        app.logger.warning("Redis operation failed: %s", type(error).__name__)
        return jsonify(error="Datastore unavailable"), 503

    @app.get("/")
    def index():
        tasks = store.lrange("tasks", 0, -1)
        return render_template("index.html", tasks=tasks, replica=socket.gethostname())

    @app.get("/api/tasks")
    def get_tasks():
        return jsonify(tasks=store.lrange("tasks", 0, -1), replica=socket.gethostname())

    @app.post("/api/tasks")
    def add_task():
        data = request.get_json(silent=True) if request.is_json else request.form
        task = data.get("task") if isinstance(data, dict) or not request.is_json else None
        if not isinstance(task, str) or not 1 <= len(task.strip()) <= 200:
            return jsonify(error="Task must be 1 to 200 characters"), 400
        task = task.strip()
        store.rpush("tasks", task)
        app.logger.info("Task created")
        if request.is_json:
            return jsonify(task=task), 201
        return redirect(url_for("index"), code=303)

    app.logger.setLevel(logging.INFO)
    return app

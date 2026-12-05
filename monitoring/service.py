import os
import threading
from queue import Queue
import time
from monitoring.watcher import FolderWatcher
from database import Database


event_queue = Queue()


def handle_event(event, folder_id):
    event_queue.put((event, folder_id))


def process_events(db):
    total_events = 0

    while True:
        item = event_queue.get()

        try:
            if item is None:
                print(f"Total processed events: {total_events}")
                break

            event, folder_id = item

            event_type = event.action

            if event_type == "moved":
                event_type = "renamed"

            db.log_event(
                folder_id,
                event.path,
                event_type
            )

            total_events += 1

            print(
                f"Event: {total_events} | "
                f"Folder ID: {folder_id} | "
                f"Action: {event_type} | "
                f"Name: {event.name} | "
                f"Size: {event.size} | "
                f"Time: {event.time} | "
                f"Saved to database"
            )

        except Exception as error:
            print(f"Error saving event: {error}")

        finally:
            event_queue.task_done()


def get_active_folders(db):
    return db.conn.execute(
        "SELECT id, path FROM watched_folder "
        "WHERE status = 'active'"
    ).fetchall()


def update_heartbeat(db):
    db.conn.execute("""
        INSERT INTO setting (
            setting_key,
            setting_value,
            updated_at
        )
        VALUES (
            'monitoring_heartbeat',
            datetime('now'),
            datetime('now')
        )
        ON CONFLICT(setting_key)
        WHERE folder_id IS NULL
        DO UPDATE SET
            setting_value = datetime('now'),
            updated_at = datetime('now')
    """)

    db.conn.commit()


def check_permissions(db, watchers):
    folders = get_active_folders(db)

    active_ids = {row["id"] for row in folders}

    for folder_id in list(watchers):

        if folder_id not in active_ids:

            watchers[folder_id].stop()

            del watchers[folder_id]

            print(
                f"Monitoring stopped for folder ID: "
                f"{folder_id}"
            )


def run_worker():
    db = Database("monitor_test.db")

    try:
        process_events(db)

    finally:
        db.close()


def main():
    db = Database("monitor_test.db")

    try:
        folders = get_active_folders(db)

    finally:
        db.close()

    if not folders:
        print("No active folders found")
        return

    watchers = {}

    worker = threading.Thread(
        target=run_worker
    )

    worker.start()

    try:
        for row in folders:

            folder = row["path"]
            folder_id = row["id"]

            if not os.path.isdir(folder):
                print(f"Invalid folder: {folder}")
                continue

            watcher = FolderWatcher(
                folder=folder,
                on_event=lambda event, fid=folder_id:
                    handle_event(event, fid)
            )

            try:
                watcher.start(blocking=False)

            except OSError as error:
                print(f"Cannot watch {folder}: {error}")
                continue

            watchers[folder_id] = watcher

            print(f"Watching folder: {folder}")

        if not watchers:
            print("No folders could be monitored")
            return

        print("Monitoring service started")
        print("Heartbeat started")
        print("Permission checking started")

        heartbeat_db = Database("monitor_test.db")

        try:
            while True:

                check_permissions(
                    heartbeat_db,
                    watchers
                )

                update_heartbeat(heartbeat_db)

                time.sleep(1)

        finally:
            heartbeat_db.close()

    except KeyboardInterrupt:
        print("Stopping monitoring service")

    finally:
        for watcher in watchers.values():
            watcher.stop()

        event_queue.put(None)
        event_queue.join()
        worker.join()


if __name__ == "__main__":
    main()
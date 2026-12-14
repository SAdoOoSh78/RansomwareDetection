import os
import threading
from queue import Queue
import time
from monitoring.watcher import FolderWatcher
from database import Database

event_queue = Queue()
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
#oche will help me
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
def sync_watchers(db, watchers, skipped):
    """
    Keep the running watchers in step with the database, so changes made on
    the dashboard (add / pause / resume / withdraw a folder) apply without a restart.
    """
    active = {row["id"]: row["path"] for row in get_active_folders(db)}
    # stop folders that were paused, withdrawn or became unreadable
    for folder_id in list(watchers):
        if folder_id not in active:
            watchers.pop(folder_id).stop()
            print(f"Monitoring stopped for folder ID: {folder_id}")
    # start folders that are new or resumed
    for folder_id, folder in active.items():
        if folder_id in watchers:
            continue
        if not os.path.isdir(folder):
            if folder_id not in skipped:
                print(f"Invalid folder: {folder}")
                skipped.add(folder_id)
            continue
        watcher = FolderWatcher(folder=folder, event_queue=event_queue, folder_id=folder_id)
        try:
            watcher.start(blocking=False)
        except OSError as error:
            if folder_id not in skipped:
                print(f"Cannot watch {folder}: {error}")
                skipped.add(folder_id)
            continue
        skipped.discard(folder_id)
        watchers[folder_id] = watcher
        print(f"Watching folder: {folder}")
def run_worker():
    db = Database()
    try:
        process_events(db)
    finally:
        db.close()
def main():
    watchers = {}
    skipped = set()  # folders that could not be watched (printed once)
    worker = threading.Thread(target=run_worker, daemon=True)
    worker.start()
    db = Database()
    print("Monitoring service started")
    try:
        while True:
            try:
                sync_watchers(db, watchers, skipped)
                update_heartbeat(db)
            except Exception as error:  # e.g. database busy: try again next second
                print(f"Monitoring error: {error}")
            time.sleep(1)
    except KeyboardInterrupt:
        print("Stopping monitoring service")
    finally:
        for watcher in watchers.values():
            watcher.stop()
        event_queue.put(None)
        event_queue.join()
        worker.join()
        db.close()
if __name__ == "__main__":
    main()
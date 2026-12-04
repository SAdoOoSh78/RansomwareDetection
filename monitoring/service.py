import os
import threading
from queue import Queue

import config
from monitoring.watcher import FolderWatcher


event_queue = Queue()


def handle_event(event):
    event_queue.put(event)


def process_events():
    total_events = 0

    while True:
        event = event_queue.get()

        try:
            if event is None:
                print(f"Total processed events: {total_events}")
                break

            total_events += 1

            print(
                f"Event: {total_events} | "
                f"Action: {event.action} | "
                f"Name: {event.name} | "
                f"Size: {event.size} | "
                f"Time: {event.time}"
            )
        finally:
            event_queue.task_done()


def main():
    folder = config.WATCHED_FOLDER

    os.makedirs(folder, exist_ok=True)

    worker = threading.Thread(target=process_events)
    worker.start()

    watcher = FolderWatcher(
        folder=folder,
        on_event=handle_event
    )

    print("Monitoring service started")
    print(f"Watching folder: {folder}")

    try:
        watcher.start()
    finally:
        event_queue.put(None)
        event_queue.join()
        worker.join()


if __name__ == "__main__":
    main()
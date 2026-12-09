import os
import time
from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler
import config

class FileEvent:
    def __init__(self, action, path):
        self.action = action
        self.path = path
        self.name = os.path.basename(path)
        self.time = time.time()
        try:
            self.size = os.path.getsize(path)
        except OSError:
            self.size = None

def ignore_file(path):
    name = os.path.basename(path)
    if name in config.IGNORE_NAMES:
        return True
    for suffix in config.IGNORE_SUFFIXES:
        if name.endswith(suffix):
            return True
    return False

class _Handler(FileSystemEventHandler):
    def __init__(self, event_queue, folder_id):
     self.event_queue = event_queue
     self.folder_id = folder_id
    def send_event(self, action, path):
     if ignore_file(path):
        return

     event = FileEvent(action, path)
     self.event_queue.put((event, self.folder_id))
    def on_created(self, event):
        if not event.is_directory:
            self.send_event("created", event.src_path)
    def on_modified(self, event):
        if not event.is_directory:
            self.send_event("modified", event.src_path)
    def on_deleted(self, event):
        if not event.is_directory:
            self.send_event("deleted", event.src_path)
    def on_moved(self, event):
        if not event.is_directory:
            self.send_event("moved", event.dest_path)

class FolderWatcher:
   def __init__(self, folder, event_queue, folder_id):
    self.folder = folder
    self.handler = _Handler(event_queue, folder_id)
    self.observer = Observer()
   def start(self, blocking=True):
        self.observer.schedule(self.handler, self.folder, recursive=True)
        self.observer.start()
        if not blocking:
            return
        try:
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            self.stop()
   def stop(self):
        self.observer.stop()
        self.observer.join()

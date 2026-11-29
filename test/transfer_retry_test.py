import threading
from database import transfer_money


def make_transfer(transfer_id):
    transfer_money(transfer_id, 1, 2, 1)


threads = []

for i in range(62, 82):
    thread = threading.Thread(target=make_transfer, args=(i,))
    threads.append(thread)


for thread in threads:
    thread.start()


for thread in threads:
    thread.join()


print("\nAll transfers finished.")
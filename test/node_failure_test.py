from database import transfer_money, show_accounts

print("Testing Node Failure...")

print("\nTrying to transfer money while Node1 is down:")

result = transfer_money(82, 1, 2, 10)

print("\nTransfer Result:", result)

print("\nFinal Accounts:")
show_accounts()

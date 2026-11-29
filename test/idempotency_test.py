from database import transfer_money, show_accounts


print("First request:")
transfer_money(40, 1, 2, 10)


print("\nSecond request (same transfer):")
transfer_money(40, 1, 2, 10)


print("\nThird request (different amount):")
transfer_money(40, 1, 2, 20)


print("\nFinal Accounts:")
show_accounts()
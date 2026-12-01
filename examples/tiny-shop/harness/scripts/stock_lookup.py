"""Print stock for one SKU straight from the database."""
import sys

print('stock for', sys.argv[1:] or 'all')

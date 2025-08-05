#!/usr/bin/env python3
import sqlite3

try:
    conn = sqlite3.connect('climate_funding.db')
    cursor = conn.cursor()
    
    # Check table schema
    cursor.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='funding_events';")
    schema = cursor.fetchone()
    print("Table schema:")
    print(schema[0] if schema else "Table not found")
    print()
    
    # Count records
    cursor.execute("SELECT COUNT(*) FROM funding_events;")
    count = cursor.fetchone()[0]
    print(f"Total records: {count}")
    
    # Show sample records
    if count > 0:
        cursor.execute("SELECT startup_name, funding_amount, funding_stage, source_url FROM funding_events LIMIT 5;")
        records = cursor.fetchall()
        print("\nSample records:")
        for record in records:
            print(f"- {record[0]} | {record[1]} | {record[2]} | {record[3][:50]}...")
    
    conn.close()
    
except Exception as e:
    print(f"Error: {e}")
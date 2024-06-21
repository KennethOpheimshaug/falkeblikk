import json

def format_and_convert_to_json(input_file_path, output_file_path):
    with open(input_file_path, 'r', encoding='utf-8') as file:
        lines = file.readlines()

    formatted_lines = []
    record = []
    records = []
    current_record = {}

    for line in lines:
        line = line.strip()
        if line.startswith("LN-") or not line:
            if record:
                formatted_lines.append("\n".join(record))
                records.append(current_record)
                record = []
                current_record = {}
            if line:
                record.append(line)
                current_record["Registreringsmerke"] = line
        else:
            if ": " in line:
                parts = line.split(": ", 1)
                key = parts[0].strip()
                value = parts[1].strip()
                record.append(f"    {key}: {value}")
                current_record[key] = value
            else:
                record.append(f"        {line}")
                # Handle multi-line values (like addresses) by appending to the last key
                if current_record:
                    last_key = list(current_record.keys())[-1]
                    current_record[last_key] += " " + line.strip()

    if record:
        formatted_lines.append("\n".join(record))
        records.append(current_record)

    with open(output_file_path, 'w', encoding='utf-8') as file:
        file.write("\n\n".join(formatted_lines))

    # Convert records to JSON format
    json_output_path = output_file_path.replace('.txt', '.json')
    with open(json_output_path, 'w', encoding='utf-8') as json_file:
        json.dump(records, json_file, ensure_ascii=False, indent=4)

# Example usage
input_file_path = 'Data/formatted_mfr.txt'
output_file_path = 'Data/new_mfr.txt'
format_and_convert_to_json(input_file_path, output_file_path)

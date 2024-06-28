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
    # input_file_path = 'Data/formatted_mfr.txt'
    # output_file_path = 'Data/new_mfr.txt'
    # format_and_convert_to_json(input_file_path, output_file_path)



def merge_json_objects():
    with open('Data/mikroflyregister.json', 'r', encoding='utf-8') as file:
        json_content = file.read()
        json_objects = json.loads(json_content)
    merged_objects = []
    current_object = {}

    for obj in json_objects:
        if "Registreringsmerke" in obj:
            if current_object:
                merged_objects.append(current_object)
            current_object = obj
        else:
            current_object.update(obj)
    
    if current_object:
        merged_objects.append(current_object)
    
    return merged_objects

# Example usage

# merged_objects = merge_json_objects()

# Write merged_objects to a new file called mikroflyregister_new.json
# with open('Data/mikroflyregister_new.json', 'w', encoding='utf-8') as file:
#     json.dump(merged_objects, file, ensure_ascii=False, indent=4)

# Print the merged JSON objects
# for obj in merged_objects:
#     print(json.dumps(obj, ensure_ascii=False, indent=4))


def format_json_objects(input_file_path, output_file_path):
    with open(input_file_path, 'r', encoding='utf-8') as file:
        json_objects = json.load(file)

    merged_objects = []
    current_object = {}

    for obj in json_objects:
        if "Registreringsmerke" in obj:
            if current_object:
                merged_objects.append(current_object)
            current_object = obj
        else:
            current_object.update(obj)
    
    if current_object:
        merged_objects.append(current_object)

    # Reorder each object to follow the correct pattern
    for obj in merged_objects:
        ordered_obj = {
            "Registreringsmerke": obj.pop("Registreringsmerke", None),
            "Kategori": obj.pop("Kategori", None),
            "Antall seter": obj.pop("Antall seter", None),
            "Serienummer": obj.pop("Serienummer", None),
            "Fabrikasjonsår": obj.pop("Fabrikasjonsår", None),
            "Utstedt": obj.pop("Utstedt", None),
            "Fornyet": obj.pop("Fornyet", None),
            "Utløper": obj.pop("Utløper", None),
            "Eier": obj.pop("Eier", None),
            "Klubbtilhørighet": obj.pop("Klubbtilhørighet", None)
        }
        # Remove None values
        ordered_obj = {k: v for k, v in ordered_obj.items() if v is not None}
        obj.update(ordered_obj)

    with open(output_file_path, 'w', encoding='utf-8') as file:
        json.dump(merged_objects, file, ensure_ascii=False, indent=4)

# Example usage
input_file_path = 'Data/mikroflyregister.json'  # Replace with the actual path to your input file
output_file_path = 'Data/new_mikroflyregister.json'  # Replace with the actual path to your output file
format_json_objects(input_file_path, output_file_path)



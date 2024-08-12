import json

def load_json(file_path):
    with open(file_path) as f:
        return json.load(f)
    

def write_to_file(file_path, data, title):
    with open(file_path, 'w') as file:
        file.write(f"{title}:\n")
        for item in data:
            file.write(str(item) + "\n")
            file.write("\n")
            file.write("\n")

def write_to_summary(file_path, data, title):
    with open(file_path, 'w') as file:
        file.write(f"{title}:\n")
        if isinstance(data, str):
            file.write(data)
        else:
            for item in data:
                file.write(str(item) + "\n")

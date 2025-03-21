import re

def extract_grunnform(input_file, output_file):
    encodings = ['utf-8', 'latin1', 'iso-8859-1']  # Try different encodings
    for encoding in encodings:
        try:
            with open(input_file, 'r', encoding=encoding, errors='strict') as infile, open(output_file, 'w', encoding='utf-8') as outfile:
                grunnform_words = []
                
                for line in infile:
                    parts = line.strip().split('\t')  # Split by tab
                    if len(parts) > 2:
                        grunnform_words.append(parts[2])  # Extract GRUNNFORM column
                
                outfile.write('\n'.join(grunnform_words))
            
            print(f"Extracted {len(grunnform_words)} words to {output_file}")
            break  # Stop trying encodings if successful
        except UnicodeDecodeError:
            print(f"Encoding {encoding} failed, trying next...")
    else:
        print("Failed to read the file with all attempted encodings.")

if __name__ == "__main__":
    input_filename = "C:/Users/KennethOpheimshaug/Dev/geosint/Utils/lemma.txt"
    output_filename = "grunnform_words.txt"
    extract_grunnform(input_filename, output_filename)

    
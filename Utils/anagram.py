import json
from collections import Counter
import time

encodings = ('utf-8', 'latin1', 'iso-8859-1')
for encoding in encodings:
    try:
        with open('./Data/ordliste.txt', 'r', encoding=encoding) as f:
            dictionary = f.read()
            dictionary = [x.lower() for x in dictionary.split('\n')]
            break
    except UnicodeDecodeError:
        continue

# Load synonyms from synonymer.txt
for encoding in encodings:
    try:
        with open('./Data/synonymer.txt', 'r', encoding=encoding) as f:
            synonyms_data = json.load(f)
            break
    except (UnicodeDecodeError, json.JSONDecodeError):
        synonyms_data = {}
        continue

def get_synonyms(word):
    """Return a dictionary of {origin_word: modified_synonym_list} where the word appears."""
    results = {}
    for origin_word, synonym_list in synonyms_data.items():
        for synonyms in synonym_list:
            if word in synonyms:
                modified_synonyms = [f"###{s}###" if s == word else s for s in synonyms]
                results[origin_word] = modified_synonyms
    return results

def return_anagrams(letters: str) -> dict:
    global dictionary
    assert isinstance(letters, str), 'Scrambled letters should only be of type string.'

    letters = letters.lower()
    letters_count = Counter(letters)

    anagrams = set()
    for word in dictionary:
        word_count = Counter(word)
        # Ensure the word only contains input letters and uses all of them at least once
        if all(letters_count[c] > 0 for c in letters) and word_count.keys() <= letters_count.keys() and all(word_count[c] >= 1 for c in letters_count):
            anagrams.add(word)
    
    anagrams.discard('')
    
    # Find synonyms for each anagram
    anagram_synonyms = {word: get_synonyms(word) for word in anagrams}
    
    return anagram_synonyms

if __name__ == '__main__':
    start = time.time()
    print("Starting...")
    search_term = input("Enter search term: ")
    anagram_results = return_anagrams(search_term)
    
    total_anagrams = len(anagram_results)
    total_synonyms = sum(len(synonyms) for synonyms in anagram_results.values())
    
    with open("anagram_synonyms_results.txt", "w", encoding="utf-8") as file:
        file.write(f"Anagram result: ({total_anagrams})\n\n")
        for anagram in anagram_results:
            file.write(f"{anagram}\n")
        
        file.write(f"\nSynonyms found from anagram: ({total_synonyms})\n\n")
        for anagram, synonym_dict in anagram_results.items():
            for origin_word, synonyms in synonym_dict.items():
                file.write(f"{origin_word}: {', '.join(synonyms)}\n")
    
    stop = time.time()
    print(f"Number of anagrams: {total_anagrams}")
    print(f"Number of synonyms found: {total_synonyms}")
    print(f"Results are stored in anagram_synonyms_results.txt")
    print(f"Time Taken: {round(stop - start, 2)} seconds")
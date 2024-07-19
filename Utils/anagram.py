from collections import Counter
import sys
import time


# TODO: 
    # Legge til at en skal bruke alle bokstavene minst 1 gang. 


encodings=('utf-8', 'latin1', 'iso-8859-1')
for encoding in encodings:
    try:
        with open('./Data/ordliste.txt', 'r', encoding=encoding) as f:
            dictionary = f.read()
            dictionary = [x.lower() for x in dictionary.split('\n')]
            break
    except UnicodeDecodeError:
        continue

def return_anagrams(letters: str) -> list:
    global dictionary
    assert isinstance(letters,
                      str), 'Scrambled letters should only be of type string.'

    letters = letters.lower()

    letters_count = Counter(letters)

    anagrams = set()
    for word in dictionary:
        if not set(word) - set(letters):
            check_word = set()
            for k, v in Counter(word).items():
                if v <= letters_count[k]:
                    check_word.add(k)
                    if v < letters_count[k]:
                        check_word.add(k)
            if len(check_word) <= len(word):
                anagrams.add(word)

                
    anagrams.remove('')
    anagrams = list(filter(lambda i: len(i) >= len(letters), anagrams))

    return sorted(list(anagrams), key=lambda x: len(x))


if __name__ == '__main__':
    start = time.time()
    print("Starting...")
    test_anagrams = return_anagrams(sys.argv[1])
    print(test_anagrams)
    stop = time.time()
    print(f"Number of anagrams: {len(test_anagrams)}")
    print(f"Time Taken: {round(stop - start, 2)} seconds")
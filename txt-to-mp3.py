import sys
import subprocess
import os
import re
import time
import datetime
import threading
import unicodedata
from functools import lru_cache
from multiprocessing import Pool, cpu_count
import math

@lru_cache(maxsize=1)
def get_available_voices():
    """Cache wyników aby uniknąć wielokrotnego wywoływania 'say -v ?'"""
    result = subprocess.run(['say', '-v', '?'], capture_output=True, text=True)
    voices = {}
    for line in result.stdout.split('\n'):
        line = line.strip()
        if not line or '#' not in line:
            continue

        hash_pos = line.find('#')
        if hash_pos == -1:
            continue

        voice_part = line[:hash_pos].strip()
        parts = voice_part.split()
        if len(parts) < 2:
            continue

        lang_code = parts[-1]
        if '_' not in lang_code:
            continue

        lang = lang_code.split('_')[0].upper()
        voice_name = ' '.join(parts[:-1])

        if lang not in voices:
            voices[lang] = []
        voices[lang].append(voice_name)

    return voices

def show_progress(file, stop_event, stage):
    """Zoptymalizowany progress - mniej częste sprawdzanie pliku"""
    last_size = 0
    check_interval = 0.5
    while not stop_event.is_set():
        if os.path.exists(file):
            try:
                current_size = os.path.getsize(file)
                if current_size > last_size:
                    mb_size = current_size / (1024 * 1024)
                    print(f"\r -> {stage} Progress: {mb_size:.2f} MB", end="", flush=True)
                    last_size = current_size
            except OSError:
                pass
        time.sleep(check_interval)

def get_language_code(voice, voices):
    for lang, voice_list in voices.items():
        if voice in voice_list:
            return lang.lower()
    return "unknown"

def format_time_duration(seconds):
    """Formatuje czas w sekundach na czytelny format"""
    if seconds < 60:
        return f"{seconds:.1f}s"
    elif seconds < 3600:
        minutes = int(seconds // 60)
        secs = seconds % 60
        return f"{minutes}m {secs:.1f}s"
    else:
        hours = int(seconds // 3600)
        minutes = int((seconds % 3600) // 60)
        secs = seconds % 60
        return f"{hours}h {minutes}m {secs:.1f}s"

# Pre-kompilowany regex dla lepszej wydajności
PROBLEMATIC_CHARS_PATTERN = re.compile(r'[`\\$!]')

def find_problematic_characters(text):
    """Zoptymalizowana detekcja problematycznych znaków"""
    problematic_chars = []

    for match in PROBLEMATIC_CHARS_PATTERN.finditer(text):
        pos = match.start()
        char = match.group()
        if pos == 0 or text[pos-1] != '\\':
            problematic_chars.append((pos, char, ord(char), "Shell special character"))

    for i, char in enumerate(text):
        char_code = ord(char)
        category = unicodedata.category(char)

        if category.startswith('C') and char not in '\n\r\t':
            problematic_chars.append((i, char, char_code, f"Control character ({category})"))
        elif char_code > 65535:
            problematic_chars.append((i, char, char_code, "Extended Unicode"))

    problematic_chars.sort(key=lambda x: x[0])
    return problematic_chars

def get_line_number(text, position):
    """Zwraca numer linii dla danej pozycji w tekście"""
    return text[:position].count('\n') + 1

def get_context_around_position(text, position, context_length=50):
    """Zmniejszony domyślny kontekst dla szybszego działania"""
    start = max(0, position - context_length)
    end = min(len(text), position + context_length)
    before = text[start:position]
    after = text[position:end]
    return before, after

# Pre-zdefiniowany słownik zamian dla lepszej wydajności
TEXT_REPLACEMENTS = {
    '"': '"',
    '"': '"',
    ''': "'",
    ''': "'",
    '—': '-',
    '–': '-',
    '…': '...',
    '`': "'",
    '\u00a0': ' ',
    '\u2028': '\n',
    '\u2029': '\n\n',
}

def clean_text_for_say(text):
    """Zoptymalizowane czyszczenie tekstu"""
    cleaned_text = text
    for old, new in TEXT_REPLACEMENTS.items():
        if old in cleaned_text:
            cleaned_text = cleaned_text.replace(old, new)

    filtered_chars = []
    for char in cleaned_text:
        char_code = ord(char)

        if char_code < 128:
            if char_code >= 32 or char in '\n\r\t':
                filtered_chars.append(char)
        else:
            category = unicodedata.category(char)
            if (category.startswith(('L', 'N', 'P', 'Z')) or
                category == 'Sm'):
                filtered_chars.append(char)

    return ''.join(filtered_chars)

def split_text_by_paragraphs(text, num_parts):
    """
    Podziel tekst na określoną liczbę części, zachowując akapity.
    Każda część kończy się nową linią (akapitem).
    """
    if num_parts <= 1:
        return [text]

    # Znajdź wszystkie pozycje podwójnych nowych linii (końce akapitów)
    paragraph_ends = []
    for i, char in enumerate(text):
        if char == '\n':
            # Sprawdź czy to koniec akapitu (podwójna nowa linia lub koniec tekstu)
            if i + 1 < len(text) and text[i + 1] == '\n':
                paragraph_ends.append(i + 2)  # Po podwójnej nowej linii
            elif i == len(text) - 1:
                paragraph_ends.append(i + 1)  # Koniec tekstu

    # Jeśli nie ma wyraźnych akapitów, znajdź pojedyncze nowe linie
    if not paragraph_ends:
        paragraph_ends = [i + 1 for i, char in enumerate(text) if char == '\n']

    # Jeśli nadal nie ma podziałów, podziel na równe części na granicach słów
    if not paragraph_ends:
        words = text.split()
        words_per_part = len(words) // num_parts
        parts = []
        for i in range(num_parts):
            start_idx = i * words_per_part
            end_idx = (i + 1) * words_per_part if i < num_parts - 1 else len(words)
            parts.append(' '.join(words[start_idx:end_idx]))
        return parts

    if not paragraph_ends:
        return [text]

    # Dodaj początek i koniec tekstu
    paragraph_ends = [0] + paragraph_ends
    if paragraph_ends[-1] != len(text):
        paragraph_ends.append(len(text))

    # Oblicz docelowy rozmiar każdej części
    total_length = len(text)
    target_size = total_length // num_parts

    parts = []
    current_start = 0

    for part_num in range(num_parts):
        if part_num == num_parts - 1:
            # Ostatnia część - weź wszystko co zostało
            parts.append(text[current_start:])
            break

        # Znajdź najlepszy punkt końca dla tej części
        target_end = current_start + target_size

        # Znajdź najbliższy koniec akapitu
        best_end = paragraph_ends[-1]  # Domyślnie koniec tekstu
        min_distance = float('inf')

        for end_pos in paragraph_ends:
            if end_pos > current_start:  # Musi być po początku
                distance = abs(end_pos - target_end)
                if distance < min_distance:
                    min_distance = distance
                    best_end = end_pos

        # Dodaj część
        part_text = text[current_start:best_end].strip()
        if part_text:  # Tylko niepuste części
            parts.append(part_text)

        current_start = best_end

        # Usuń użyte punkty końca
        while paragraph_ends and paragraph_ends[0] <= best_end:
            paragraph_ends.pop(0)

    # Usuń puste części i upewnij się, że mamy właściwą liczbę
    parts = [part for part in parts if part.strip()]

    return parts

def process_text_chunk(args):
    """
    Przetwarza jeden fragment tekstu na plik MP3.
    Argumenty: (chunk_text, voice, language, chunk_id, base_name, temp_dir)
    """
    chunk_text, voice, language, chunk_id, base_name, temp_dir = args

    # Nazwy plików
    temp_text_file = os.path.join(temp_dir, f"temp_text_{chunk_id}.tmp-txt")
    temp_aiff_file = os.path.join(temp_dir, f"temp_audio_{chunk_id}.aiff")
    output_mp3_file = f"{base_name}_{chunk_id}.mp3"

    process_start = time.time()

    try:
        # Zapisz tekst do pliku tymczasowego
        with open(temp_text_file, 'w', encoding='utf-8') as f:
            f.write(chunk_text)

        print(f"  Chunk {chunk_id}: Processing {len(chunk_text)} characters...")

        # Generuj AIFF z progress monitoringiem
        print(f"  Chunk {chunk_id}: Generating AIFF...")
        stop_event_aiff = threading.Event()
        progress_thread_aiff = threading.Thread(
            target=show_progress,
            args=(temp_aiff_file, stop_event_aiff, f"Chunk {chunk_id} AIFF"),
            daemon=True
        )
        progress_thread_aiff.start()

        result = subprocess.run(
            ["say", "-v", voice, "-o", temp_aiff_file, "-f", temp_text_file],
            capture_output=True, text=True, check=False
        )

        stop_event_aiff.set()
        progress_thread_aiff.join(timeout=0.5)

        if result.returncode != 0:
            raise subprocess.CalledProcessError(
                result.returncode, f"say (chunk {chunk_id})",
                stderr=result.stderr
            )

        # Konwertuj do MP3 z progress monitoringiem
        print(f"\n  Chunk {chunk_id}: Converting to MP3...")
        stop_event_mp3 = threading.Event()
        progress_thread_mp3 = threading.Thread(
            target=show_progress,
            args=(output_mp3_file, stop_event_mp3, f"Chunk {chunk_id} MP3"),
            daemon=True
        )
        progress_thread_mp3.start()

        result = subprocess.run(
            ["afconvert", "-f", "mp4f", "-d", "aac", temp_aiff_file, output_mp3_file],
            capture_output=True, text=True, check=False
        )

        stop_event_mp3.set()
        progress_thread_mp3.join(timeout=0.5)

        if result.returncode != 0:
            raise subprocess.CalledProcessError(
                result.returncode, f"afconvert (chunk {chunk_id})",
                stderr=result.stderr
            )

        # Sprawdź wynikowy plik
        if not os.path.exists(output_mp3_file) or os.path.getsize(output_mp3_file) == 0:
            raise Exception(f"MP3 file for chunk {chunk_id} was not created or is empty")

        process_time = time.time() - process_start
        file_size = os.path.getsize(output_mp3_file) / (1024 * 1024)

        print(f"  Chunk {chunk_id}: Completed in {format_time_duration(process_time)} -> {output_mp3_file} ({file_size:.2f} MB)")

        return {
            'chunk_id': chunk_id,
            'output_file': output_mp3_file,
            'process_time': process_time,
            'file_size': file_size,
            'success': True
        }

    except Exception as e:
        return {
            'chunk_id': chunk_id,
            'error': str(e),
            'success': False
        }

    finally:
        # Usuń pliki tymczasowe
        for temp_file in [temp_text_file, temp_aiff_file]:
            if os.path.exists(temp_file):
                try:
                    os.remove(temp_file)
                except:
                    pass

def txt_to_mp3_sequential(input_file, language_or_voice):
    """Sekwencyjne przetwarzanie dla małych plików - zachowuje pełną funkcjonalność v6"""
    total_start_time = time.time()

    if not os.path.exists(input_file):
        print(f"Error: File {input_file} does not exist.")
        sys.exit(1)

    voices = get_available_voices()

    if language_or_voice.upper() in voices:
        language = language_or_voice.upper()
        voice = voices[language][0]
    elif any(language_or_voice in v for v in voices.values()):
        voice = language_or_voice
        language = get_language_code(voice, voices)
    else:
        print(f"Error: Language or voice '{language_or_voice}' is not available.")
        print("Available languages and voices:")
        for lang, v in voices.items():
            print(f"{lang}: {', '.join(v)}")
        sys.exit(1)

    # Inicjalizacja zmiennych
    stop_event_aiff = None
    stop_event_mp3 = None
    progress_thread_aiff = None
    progress_thread_mp3 = None
    temp_aiff = None
    temp_text_file = None

    current_time = datetime.datetime.now().strftime("%H-%M-%S")
    base_name = os.path.splitext(os.path.basename(input_file))[0]
    output_file = f"{base_name}_{language.lower()}-{voice.lower()}.mp3"
    temp_aiff = f"__temp{current_time}-{voice}.aiff"

    try:
        print(f"Reading file: {input_file}")
        file_read_start = time.time()
        with open(input_file, 'r', encoding='utf-8') as file:
            original_text = file.read()
        file_read_time = time.time() - file_read_start

        print(f"Analyzing text ({len(original_text)} characters)...")
        analysis_start = time.time()

        # Sprawdź problematyczne znaki dla małych plików
        if len(original_text) < 50000:
            problematic_chars = find_problematic_characters(original_text)
            if problematic_chars:
                print(f"Found {len(problematic_chars)} potentially problematic characters:")
                for pos, char, code, reason in problematic_chars[:5]:
                    line_num = get_line_number(original_text, pos)
                    before, after = get_context_around_position(original_text, pos, 30)
                    print(f"  Position {pos} (line {line_num}): '{char}' (ASCII: {code}) - {reason}")
                    print(f"    Context: ...{before[-15:]}[{char}]{after[:15]}...")

                if len(problematic_chars) > 5:
                    print(f"  ... and {len(problematic_chars) - 5} more")

                print("Cleaning text...")
                text = clean_text_for_say(original_text)
                print(f"Text cleaned. New length: {len(text)} characters")
            else:
                text = original_text
                print("No problematic characters detected.")
        else:
            print("Performing basic cleaning...")
            text = clean_text_for_say(original_text)

        analysis_time = time.time() - analysis_start
        print(f"Analysis completed in {format_time_duration(analysis_time)}")

        print("Starting conversion...")

        # Generowanie pliku AIFF
        print("1st-step - Generating AIFF file...")
        aiff_start_time = time.time()

        stop_event_aiff = threading.Event()
        progress_thread_aiff = threading.Thread(
            target=show_progress,
            args=(temp_aiff, stop_event_aiff, "AIFF"),
            daemon=True
        )
        progress_thread_aiff.start()

        # Zapisz tekst do pliku tymczasowego
        temp_text_file = f"__temp_text_{current_time}.tmp-txt"
        with open(temp_text_file, 'w', encoding='utf-8') as f:
            f.write(text)

        result = subprocess.run(
            ["say", "-v", voice, "-o", temp_aiff, "-f", temp_text_file],
            capture_output=True, text=True, check=False
        )

        stop_event_aiff.set()
        progress_thread_aiff.join(timeout=1)

        aiff_time = time.time() - aiff_start_time

        if result.returncode != 0:
            print(f"\nError in 'say' command:")
            print(f"Return code: {result.returncode}")
            if result.stderr:
                print(f"Error output: {result.stderr}")
            raise subprocess.CalledProcessError(result.returncode, "say")

        if not os.path.exists(temp_aiff) or os.path.getsize(temp_aiff) == 0:
            raise Exception(f"AIFF file was not created or is empty: {temp_aiff}")

        print(f"\nAIFF generation completed in {format_time_duration(aiff_time)}")

        # Konwersja do MP3
        print("2nd-step - Converting AIFF to MP3...")
        mp3_start_time = time.time()

        stop_event_mp3 = threading.Event()
        progress_thread_mp3 = threading.Thread(
            target=show_progress,
            args=(output_file, stop_event_mp3, "MP3"),
            daemon=True
        )
        progress_thread_mp3.start()

        result = subprocess.run(
            ["afconvert", "-f", "mp4f", "-d", "aac", temp_aiff, output_file],
            capture_output=True, text=True, check=False
        )

        stop_event_mp3.set()
        progress_thread_mp3.join(timeout=1)

        mp3_time = time.time() - mp3_start_time

        if result.returncode != 0:
            print(f"\nError in 'afconvert': {result.stderr}")
            raise subprocess.CalledProcessError(result.returncode, "afconvert")

        print(f"MP3 conversion completed in {format_time_duration(mp3_time)}")

        # Zakończ
        if os.path.exists(temp_aiff):
            os.remove(temp_aiff)

        # Oblicz całkowity czas
        total_time = time.time() - total_start_time
        final_size = os.path.getsize(output_file) / (1024 * 1024)

        print(f"\n3rd-step - Conversion completed!")
        print(f"Audio file ({final_size:.2f} MB) saved as: {output_file}")
        print(f"\n=== TIMING SUMMARY ===")
        print(f"File reading:     {format_time_duration(file_read_time)}")
        print(f"Text analysis:    {format_time_duration(analysis_time)}")
        print(f"AIFF generation:  {format_time_duration(aiff_time)}")
        print(f"MP3 conversion:   {format_time_duration(mp3_time)}")
        print(f"TOTAL TIME:       {format_time_duration(total_time)}")

        # Oblicz i wyświetl szybkość przetwarzania
        chars_per_second = len(original_text) / total_time
        words_estimate = len(original_text.split())
        words_per_minute = (words_estimate / total_time) * 60

        print(f"\n=== PERFORMANCE STATS ===")
        print(f"Characters processed: {len(original_text):,}")
        print(f"Estimated words:      {words_estimate:,}")
        print(f"Processing speed:     {chars_per_second:.0f} chars/sec")
        print(f"                      {words_per_minute:.0f} words/min")
        print()

    except subprocess.CalledProcessError as e:
        print(f"\nError during conversion: Command '{e.cmd}' returned non-zero exit status {e.returncode}")
        sys.exit(1)
    except Exception as e:
        print(f"\nUnexpected error: {e}")
        sys.exit(1)
    finally:
        # Bezpieczne zatrzymanie wątków
        if stop_event_aiff:
            stop_event_aiff.set()
        if stop_event_mp3:
            stop_event_mp3.set()

        # Poczekaj na zakończenie wątków
        if progress_thread_aiff and progress_thread_aiff.is_alive():
            progress_thread_aiff.join(timeout=0.5)
        if progress_thread_mp3 and progress_thread_mp3.is_alive():
            progress_thread_mp3.join(timeout=0.5)

        # Usuń pliki tymczasowe
        if temp_aiff and os.path.exists(temp_aiff):
            try:
                os.remove(temp_aiff)
            except:
                pass

        if temp_text_file and os.path.exists(temp_text_file):
            try:
                os.remove(temp_text_file)
            except:
                pass

def txt_to_mp3_parallel(input_file, language_or_voice):
    """Równoległe przetwarzanie dla większych plików"""
    total_start_time = time.time()

    if not os.path.exists(input_file):
        print(f"Error: File {input_file} does not exist.")
        sys.exit(1)

    voices = get_available_voices()

    if language_or_voice.upper() in voices:
        language = language_or_voice.upper()
        voice = voices[language][0]
    elif any(language_or_voice in v for v in voices.values()):
        voice = language_or_voice
        language = get_language_code(voice, voices)
    else:
        print(f"Error: Language or voice '{language_or_voice}' is not available.")
        print("Available languages and voices:")
        for lang, v in voices.items():
            print(f"{lang}: {', '.join(v)}")
        sys.exit(1)

    try:
        # Wczytaj i przeanalizuj plik
        print(f"Reading and analyzing file: {input_file}")
        file_read_start = time.time()

        with open(input_file, 'r', encoding='utf-8') as file:
            original_text = file.read()

        file_size_kb = len(original_text) / 1024

        # Określ liczbę części
        if file_size_kb < 200:
            print(f"File size: {file_size_kb:.1f} KB - using sequential processing")
            return txt_to_mp3_sequential(input_file, language_or_voice)
        elif file_size_kb < 500:
            num_parts = 5
            print(f"File size: {file_size_kb:.1f} KB - splitting into {num_parts} parts")
        else:
            num_parts = 10
            print(f"File size: {file_size_kb:.1f} KB - splitting into {num_parts} parts")

        # Wyczyść tekst
        analysis_start = time.time()
        text = clean_text_for_say(original_text)
        analysis_time = time.time() - analysis_start

        print(f"Text analysis completed in {format_time_duration(analysis_time)}")

        # Podziel tekst
        print(f"Splitting text into {num_parts} parts...")
        split_start = time.time()
        text_chunks = split_text_by_paragraphs(text, num_parts)
        split_time = time.time() - split_start

        print(f"Text split completed in {format_time_duration(split_time)}")
        print(f"Created {len(text_chunks)} chunks:")
        for i, chunk in enumerate(text_chunks):
            print(f"  Chunk {i}: {len(chunk)} characters")

        # Przygotuj argumenty dla procesów
        base_name = os.path.splitext(os.path.basename(input_file))[0]
        temp_dir = f"__temp_parallel_{datetime.datetime.now().strftime('%H-%M-%S')}"
        os.makedirs(temp_dir, exist_ok=True)

        process_args = []
        for i, chunk in enumerate(text_chunks):
            process_args.append((chunk, voice, language, i, base_name, temp_dir))

        # Uruchom równoległe przetwarzanie
        print(f"\nStarting parallel processing with {min(len(text_chunks), cpu_count())} processes...")
        parallel_start = time.time()

        with Pool(processes=min(len(text_chunks), cpu_count())) as pool:
            results = pool.map(process_text_chunk, process_args)

        parallel_time = time.time() - parallel_start

        # Przeanalizuj wyniki
        successful_results = [r for r in results if r['success']]
        failed_results = [r for r in results if not r['success']]

        if failed_results:
            print(f"\nERRORS occurred in {len(failed_results)} chunks:")
            for result in failed_results:
                print(f"  Chunk {result['chunk_id']}: {result['error']}")

            if len(successful_results) == 0:
                print("All chunks failed - aborting.")
                sys.exit(1)
            else:
                print(f"Continuing with {len(successful_results)} successful chunks...")

        # Podsumowanie
        total_time = time.time() - total_start_time
        total_size = sum(r['file_size'] for r in successful_results)

        print(f"\n=== PARALLEL CONVERSION COMPLETED ===")
        print(f"Successful chunks: {len(successful_results)}/{len(text_chunks)}")
        print(f"Total output size: {total_size:.2f} MB")
        print(f"Files created:")

        for result in sorted(successful_results, key=lambda x: x['chunk_id']):
            print(f"  {result['output_file']} ({result['file_size']:.2f} MB)")

        print(f"\n=== TIMING SUMMARY ===")
        print(f"File reading:       {format_time_duration(time.time() - file_read_start - analysis_time - split_time - parallel_time)}")
        print(f"Text analysis:      {format_time_duration(analysis_time)}")
        print(f"Text splitting:     {format_time_duration(split_time)}")
        print(f"Parallel processing: {format_time_duration(parallel_time)}")
        print(f"TOTAL TIME:         {format_time_duration(total_time)}")

        # Statystyki wydajności
        chars_per_second = len(original_text) / total_time
        words_estimate = len(original_text.split())
        words_per_minute = (words_estimate / total_time) * 60

        print(f"\n=== PERFORMANCE STATS ===")
        print(f"Characters processed: {len(original_text):,}")
        print(f"Processing speed:     {chars_per_second:.0f} chars/sec")
        print(f"                      {words_per_minute:.0f} words/min")
        print(f"Parallelization:      {len(text_chunks)} chunks, {min(len(text_chunks), cpu_count())} processes")

    except Exception as e:
        print(f"\nUnexpected error: {e}")
        sys.exit(1)
    finally:
        # Cleanup temp directory
        if 'temp_dir' in locals() and os.path.exists(temp_dir):
            try:
                import shutil
                shutil.rmtree(temp_dir)
            except:
                pass

def main():
    if len(sys.argv) != 3:
        print("Usage: python txt-to-mp3_v7_parallel.py FILE.TXT LANGUAGE_OR_VOICE")
        print("Example: python txt-to-mp3_v7_parallel.py document.txt EN")
        print("         python txt-to-mp3_v7_parallel.py document.txt Samantha")
        print("")
        print("Processing modes:")
        print("  < 200KB: Sequential processing (single file)")
        print("  200-500KB: Parallel processing (5 parts)")
        print("  > 500KB: Parallel processing (10 parts)")
        sys.exit(1)

    input_file = sys.argv[1]
    language_or_voice = sys.argv[2]

    # Główna funkcja decydująca o trybie przetwarzania
    txt_to_mp3_parallel(input_file, language_or_voice)

if __name__ == "__main__":
    main()


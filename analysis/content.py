"""Content and language analysis."""
import contextlib
import io
import re
import socket
import warnings
from functools import lru_cache

import emoji
import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import CountVectorizer, TfidfVectorizer
from sklearn.decomposition import NMF
from config import BORING_PHRASES, BORING_WORDS

ATTACHMENT_CHAR = '\ufffc'
URL_RE = re.compile(r'https?://\S+|www\.\S+', re.IGNORECASE)
SKIN_TONE_RE = re.compile('[\U0001F3FB-\U0001F3FF]')
NON_ASCII_RE = re.compile(r'[^\x00-\x7f]')
TEXT_SYMBOLS = set('©®™▪▫')  # only emoji when the presentation selector (U+FE0F) follows
WORD_RE = re.compile(r"\w+(?:['’]\w+)*")


def text_series(df):
    """Text for content analysis: attachment placeholders removed, never NaN.

    Uses the 'text_clean' column from extract.py when present.
    """
    if 'text_clean' in df.columns:
        return df['text_clean'].fillna('').astype(str)
    return (df['text'].fillna('').astype(str)
            .str.replace(ATTACHMENT_CHAR, '', regex=False).str.strip())


def with_text(df):
    """Copy of df with a 'ctext' column, keeping only rows that have text to analyze."""
    out = df.copy()
    out['ctext'] = text_series(out)
    return out[out['ctext'] != '']


def _canonical_emoji(e):
    """Fold skin tones and the VS16 presentation selector so variants count as one emoji."""
    e = SKIN_TONE_RE.sub('', e)
    if not e:
        return None  # a bare skin-tone swatch is not an emoji on its own
    base = e.replace('\ufe0f', '')
    if base + '\ufe0f' in emoji.EMOJI_DATA:
        return base + '\ufe0f'
    if e in emoji.EMOJI_DATA:
        return e
    return base if base else None


def extract_emojis(text):
    """Extract emojis from text as whole sequences (ZWJ, flags, keycaps), skin tones folded."""
    if not text or not isinstance(text, str) or not NON_ASCII_RE.search(text):
        return []
    out = []
    for item in emoji.emoji_list(text):
        c = None if item['emoji'] in TEXT_SYMBOLS else _canonical_emoji(item['emoji'])
        if c:
            out.append(c)
    return out


def count_words(text):
    """Number of words in text (URLs ignored, apostrophe contractions count once)."""
    if not text:
        return 0
    return len(WORD_RE.findall(URL_RE.sub(' ', text)))


def get_top_emojis_by_year(df, top_n=10):
    """Get your top emojis (sent messages) for each year.

    top_n=None keeps every emoji (exact counts, so years can be summed for an all-time total).
    """
    df = with_text(df[df['is_from_me'] == 1])
    df['emojis'] = df['ctext'].apply(extract_emojis)

    emoji_df = df[['year', 'emojis']].assign(text=range(len(df))).explode('emojis')
    emoji_df = emoji_df[emoji_df['emojis'].notna()]

    # count: every single emoji; texts: the messages it is in
    counts = emoji_df.groupby(['year', 'emojis'])['text'].agg(count='size', texts='nunique').reset_index()
    counts['rank'] = counts.groupby('year')['count'].rank(ascending=False, method='min')
    if top_n is not None:
        counts = counts[counts['rank'] <= top_n]

    return counts.sort_values(['year', 'rank'])

def get_emoji_by_contact(df, top_n=10):
    """Get most used emojis per contact."""
    sent = with_text(df[df['is_from_me'] == 1])
    sent['emojis'] = sent['ctext'].apply(extract_emojis)

    emoji_df = sent[['contact_name', 'emojis']].explode('emojis')
    emoji_df = emoji_df[emoji_df['emojis'].notna()]

    counts = emoji_df.groupby(['contact_name', 'emojis']).size().reset_index(name='count')
    counts['rank'] = counts.groupby('contact_name')['count'].rank(ascending=False, method='min')

    top_per_contact = counts[counts['rank'] <= 5].sort_values(['contact_name', 'rank'])

    return top_per_contact

def is_question(text):
    """Check if text is a question ('?' outside of URLs)."""
    if not text or not isinstance(text, str) or '?' not in text:
        return False
    return '?' in URL_RE.sub('', text)

def get_question_ratio_by_year(df):
    """Get ratio of questions per year (sent messages that have text)."""
    sent = with_text(df[df['is_from_me'] == 1])
    sent['is_question'] = sent['ctext'].apply(is_question).astype(bool)

    yearly = sent.groupby('year').agg(
        total=('message_id', 'count'),
        questions=('is_question', 'sum'),
    ).reset_index()

    yearly['question_pct'] = yearly['questions'] / yearly['total'] * 100

    return yearly

def get_question_ratio_by_contact(df, min_messages=50):
    """Get ratio of questions per contact (sent messages that have text)."""
    sent = with_text(df[df['is_from_me'] == 1])
    sent['is_question'] = sent['ctext'].apply(is_question).astype(bool)

    by_contact = sent.groupby('contact_name').agg(
        total=('message_id', 'count'),
        questions=('is_question', 'sum'),
    ).reset_index()

    by_contact = by_contact[by_contact['total'] >= min_messages]
    by_contact['question_pct'] = by_contact['questions'] / by_contact['total'] * 100

    return by_contact.sort_values('question_pct', ascending=False)

@lru_cache(maxsize=1)
def _sentiment_analyzer():
    """NLTK's VADER, or None when its word list is missing and one try to download it fails."""
    try:
        import nltk
        from nltk.sentiment.vader import SentimentIntensityAnalyzer
        try:
            return SentimentIntensityAnalyzer()
        except LookupError:
            pass
        timeout = socket.getdefaulttimeout()
        socket.setdefaulttimeout(15)
        try:
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                nltk.download('vader_lexicon', quiet=True, print_error_to=io.StringIO())
        finally:
            socket.setdefaulttimeout(timeout)
        return SentimentIntensityAnalyzer()
    except Exception:  # no nltk, no network, no certificates, a damaged file: all mean "not available"
        print("  Note: the word list for mood statistics is not available, so they are left out.")
        return None


def calculate_sentiment(text):
    """VADER sentiment scores of a text, or None when there is no text or no analyzer."""
    analyzer = _sentiment_analyzer() if text else None
    return analyzer.polarity_scores(text) if analyzer else None

def get_sentiment_by_contact(df, min_messages=50):
    """Get average sentiment scores per contact.

    Averages only over messages that have text (attachment-only rows are not scored) and keeps
    contacts with at least `min_messages` scored messages. Reuses sentiment columns from
    add_sentiment_to_df when present.
    """
    if 'sentiment_compound' not in df.columns:
        df = add_sentiment_to_df(df)

    by_contact = df.groupby('contact_name').agg(
        total_messages=('message_id', 'count'),
        scored_messages=('sentiment_compound', 'count'),
        avg_sentiment=('sentiment_compound', 'mean'),
        avg_positive=('sentiment_pos', 'mean'),
        avg_negative=('sentiment_neg', 'mean'),
    ).reset_index()

    by_contact = by_contact[by_contact['scored_messages'] >= min_messages]

    return by_contact.sort_values('avg_sentiment', ascending=False)

def clean_text_for_phrases(text):
    """Clean text for phrase extraction, preserving contractions."""
    if not text or not isinstance(text, str):
        return ""
    text = text.replace(ATTACHMENT_CHAR, ' ').lower()
    # iPhone smart quotes -> ASCII so contractions match
    text = text.replace('\u2019', "'").replace('\u2018', "'")
    # Remove URLs
    text = re.sub(r'https?://\S+|www\.\S+|http\S+|www\S+', ' ', text)
    # Remove email addresses
    text = re.sub(r'\S+@\S+\.\S+', ' ', text)
    # Convert contractions to expanded form for better analysis
    contractions = {
        "don't": "dont", "didn't": "didnt", "doesn't": "doesnt",
        "won't": "wont", "wouldn't": "wouldnt", "couldn't": "couldnt",
        "shouldn't": "shouldnt", "can't": "cant", "haven't": "havent",
        "hasn't": "hasnt", "hadn't": "hadnt", "isn't": "isnt",
        "aren't": "arent", "wasn't": "wasnt", "weren't": "werent",
        "i'm": "im", "i've": "ive", "i'll": "ill", "i'd": "id",
        "you're": "youre", "you've": "youve", "you'll": "youll", "you'd": "youd",
        "he's": "hes", "she's": "shes", "it's": "its",
        "we're": "were", "we've": "weve", "we'll": "well", "we'd": "wed",
        "they're": "theyre", "they've": "theyve", "they'll": "theyll", "they'd": "theyd",
        "that's": "thats", "there's": "theres", "here's": "heres",
        "what's": "whats", "who's": "whos", "let's": "lets",
    }
    for contraction, expanded in contractions.items():
        text = text.replace(contraction, expanded)
    # Remove remaining punctuation except spaces
    text = re.sub(r'[^\w\s]', ' ', text)
    # Drop tokens containing digits (times, prices, codes, URL remnants) and underscores
    text = re.sub(r'\b\w*[\d_]\w*\b', ' ', text)
    text = ' '.join(text.split())
    return text


def _clean_sent_texts(df):
    """Sent messages that have text, with a 'clean_text' column for phrase/topic work."""
    sent = with_text(df[df['is_from_me'] == 1])
    if 'clean_text' in sent.columns:
        sent = sent.copy()
    else:
        sent['clean_text'] = sent['ctext'].apply(clean_text_for_phrases)
    return sent[sent['clean_text'] != '']

def is_substring_of_existing(phrase, existing_phrases):
    """Check if phrase is a substring of any existing phrase or vice versa."""
    for existing in existing_phrases:
        if phrase in existing or existing in phrase:
            return True
    return False

def get_top_phrases_by_year(df, n_phrases=20):
    """Get top phrases for each year, excluding boring ones and deduplicating."""
    sent = _clean_sent_texts(df)

    results = []

    for year in sorted(sent['year'].unique()):
        year_texts = sent[sent['year'] == year]['clean_text'].tolist()
        if len(year_texts) < 3:
            continue

        # Require 3-5 word phrases; keep 1-character tokens ('i', 'u', 'a') so phrases are verbatim
        vectorizer = CountVectorizer(ngram_range=(3, 5), min_df=3, max_df=0.5,
                                     token_pattern=r'(?u)\b\w+\b')
        try:
            X = vectorizer.fit_transform(year_texts)
            phrases = vectorizer.get_feature_names_out()
            counts = X.sum(axis=0).A1

            phrase_counts = list(zip(phrases, counts))
            phrase_counts.sort(key=lambda x: x[1], reverse=True)

            filtered = []
            filtered_phrases = []  # Track phrases for deduplication
            for phrase, count in phrase_counts:
                is_boring = False

                # Check if phrase contains boring phrase
                for boring in BORING_PHRASES:
                    if boring in phrase or phrase in boring:
                        is_boring = True
                        break

                words = phrase.split()

                # Skip if ALL words are boring
                if all(w in BORING_WORDS for w in words):
                    is_boring = True

                # Also skip if fewer than 2 non-boring words
                non_boring_count = sum(1 for w in words if w not in BORING_WORDS)
                if non_boring_count < 2:
                    is_boring = True

                # Skip if this phrase is a substring of existing or vice versa
                if is_substring_of_existing(phrase, filtered_phrases):
                    is_boring = True

                if not is_boring:
                    filtered.append({'year': year, 'phrase': phrase, 'count': int(count)})
                    filtered_phrases.append(phrase)

                if len(filtered) >= n_phrases:
                    break

            results.extend(filtered)
        except ValueError:  # too few messages for any phrase to repeat
            continue

    return pd.DataFrame(results, columns=['year', 'phrase', 'count'])

def get_unique_words_by_year(df, n_words=10):
    """Find words that spiked in specific years using TF-IDF."""
    sent = _clean_sent_texts(df)
    if sent.empty:
        return pd.DataFrame(columns=['year', 'word', 'tfidf_score'])

    yearly_texts = sent.groupby('year')['clean_text'].apply(' '.join).reset_index()

    vectorizer = TfidfVectorizer(min_df=1, stop_words='english', max_features=5000)
    try:
        X = vectorizer.fit_transform(yearly_texts['clean_text'])
    except ValueError:  # nothing but stop words
        return pd.DataFrame(columns=['year', 'word', 'tfidf_score'])
    features = vectorizer.get_feature_names_out()

    results = []
    for idx, year in enumerate(yearly_texts['year']):
        scores = X[idx].toarray().flatten()
        top_indices = scores.argsort()[-n_words*3:][::-1]

        count = 0
        for i in top_indices:
            word = features[i]
            if word not in BORING_WORDS and len(word) > 2:
                results.append({
                    'year': year,
                    'word': word,
                    'tfidf_score': float(scores[i])
                })
                count += 1
                if count >= n_words:
                    break

    return pd.DataFrame(results, columns=['year', 'word', 'tfidf_score'])

def normalize_word(word):
    """Normalize word for deduplication (handle singular/plural)."""
    word = word.lower().strip()
    # Simple plural handling
    if word.endswith('ies'):
        return word[:-3] + 'y'  # companies -> company
    if word.endswith('es') and len(word) > 3:
        return word[:-2]  # boxes -> box
    if word.endswith('s') and not word.endswith('ss') and len(word) > 2:
        return word[:-1]  # friends -> friend
    return word

def is_duplicate_word(word, existing_words):
    """Check if word is a duplicate (including singular/plural variants)."""
    norm_word = normalize_word(word)
    for existing in existing_words:
        norm_existing = normalize_word(existing)
        if norm_word == norm_existing:
            return True
        # Also check if one contains the other
        if norm_word in norm_existing or norm_existing in norm_word:
            return True
    return False

def get_topics_by_year(df, n_topics=5, n_top_words=8):
    """Extract topics per year using NMF, focusing on meaningful nouns/topics."""
    sent = _clean_sent_texts(df)

    results = []

    for year in sorted(sent['year'].unique()):
        year_texts = sent[sent['year'] == year]['clean_text'].tolist()

        if len(year_texts) < 100:
            continue

        k = min(n_topics, len(year_texts) // 20)
        try:
            # Use both unigrams and bigrams to capture compound topics like "machine learning"
            X, features = _fit_tfidf(year_texts, k, max_features=2000, min_df=5, max_df=0.7)
            nmf = _fit_nmf(X, k)

            for topic_idx, topic in enumerate(nmf.components_):
                top_word_indices = topic.argsort()[-n_top_words*3:][::-1]

                # Filter to meaningful words, deduplicating singular/plural
                top_words = []
                for i in top_word_indices:
                    word = features[i]
                    # Skip if single word and in boring words
                    if ' ' not in word and word in BORING_WORDS:
                        continue
                    # Skip if bigram and both words are boring
                    if ' ' in word:
                        parts = word.split()
                        if all(p in BORING_WORDS for p in parts):
                            continue
                    # Skip very short words
                    if len(word.replace(' ', '')) < 3:
                        continue
                    # Skip duplicates (singular/plural)
                    if is_duplicate_word(word, top_words):
                        continue
                    top_words.append(word)
                    if len(top_words) >= 5:
                        break

                if top_words:
                    results.append({
                        'year': year,
                        'topic_id': topic_idx,
                        'top_words': ', '.join(top_words),
                    })
        except ValueError:  # too few different words
            continue

    return pd.DataFrame(results, columns=['year', 'topic_id', 'top_words'])

def get_topics_by_contact(df, contacts=None, n_topics=3, n_top_words=5):
    """Extract topics per contact, focusing on meaningful nouns/topics."""
    sent = _clean_sent_texts(df)

    if contacts is None:
        top = sent.groupby('contact_name').size().sort_values(ascending=False).head(10)
        contacts = top.index.tolist()

    results = []

    for contact in contacts:
        contact_texts = sent[sent['contact_name'] == contact]['clean_text'].tolist()

        if len(contact_texts) < 50:
            continue

        k = min(n_topics, len(contact_texts) // 20)
        try:
            X, features = _fit_tfidf(contact_texts, k, max_features=500, min_df=3, max_df=0.8)
            nmf = _fit_nmf(X, k)

            for topic_idx, topic in enumerate(nmf.components_):
                top_word_indices = topic.argsort()[-n_top_words*3:][::-1]

                # Filter to meaningful words
                top_words = []
                for i in top_word_indices:
                    word = features[i]
                    if ' ' not in word and word in BORING_WORDS:
                        continue
                    if ' ' in word:
                        parts = word.split()
                        if all(p in BORING_WORDS for p in parts):
                            continue
                    if len(word.replace(' ', '')) < 3:
                        continue
                    top_words.append(word)
                    if len(top_words) >= n_top_words:
                        break

                if top_words:
                    results.append({
                        'contact_name': contact,
                        'topic_id': topic_idx,
                        'top_words': ', '.join(top_words),
                    })
        except ValueError:  # too few different words
            continue

    return pd.DataFrame(results, columns=['contact_name', 'topic_id', 'top_words'])

def _fit_tfidf(texts, n_components, max_features, min_df, max_df):
    """Fit a uni+bigram TF-IDF, relaxing min_df/max_df if the vocabulary is too small for NMF."""
    attempts = [(min_df, max_df), (2, 0.9), (1, 0.95)]
    last_err = None
    for mn, mx in attempts:
        vectorizer = TfidfVectorizer(
            max_features=max_features,
            min_df=mn,
            max_df=mx,
            stop_words='english',
            ngram_range=(1, 2),
        )
        try:
            X = vectorizer.fit_transform(texts)
        except ValueError as e:
            last_err = e
            continue
        if n_components >= 1 and X.shape[1] >= n_components:
            return X, vectorizer.get_feature_names_out()
        last_err = ValueError(f"vocabulary of {X.shape[1]} terms is smaller than {n_components} topics")
    raise last_err or ValueError("no documents")


def _fit_nmf(X, n_components):
    """Topics as non-negative factors. Quiet: Apple's math library sets off numpy warnings about
    results that are fine, and a fit that stops at max_iter is good enough here."""
    with np.errstate(all='ignore'), warnings.catch_warnings():
        warnings.simplefilter('ignore')
        return NMF(n_components=n_components, random_state=42, max_iter=500).fit(X)


def add_sentiment_to_df(df):
    """Add VADER sentiment columns. Messages without text (attachment-only etc.) get NaN, so
    they don't drag averages toward neutral; without VADER's word list every row does."""
    scores = [calculate_sentiment(t) or {} for t in text_series(df)]
    return df.assign(**{f'sentiment_{k}': np.array([s.get(k, np.nan) for s in scores], dtype=float)
                        for k in ('compound', 'pos', 'neg')})

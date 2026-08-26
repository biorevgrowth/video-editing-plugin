# Transcript contract

Normalize every transcription provider into this shape while retaining the unmodified provider response under `work/transcripts/raw/`.

```json
{
  "schemaVersion": "1.0",
  "source": "camera/A001C003.mp4",
  "language": "en",
  "durationSeconds": 62.14,
  "provider": {
    "name": "local-whisper",
    "model": "large-v3",
    "createdAt": "2026-07-18T09:00:00Z"
  },
  "text": "Hey everyone, it is ...",
  "segments": [
    {
      "start": 1.02,
      "end": 3.38,
      "text": "Hey everyone, it is ..."
    }
  ],
  "words": [
    {
      "text": "Hey",
      "start": 1.02,
      "end": 1.50,
      "confidence": 0.97
    }
  ],
  "corrections": [
    {
      "from": "Sark",
      "to": "Thariq",
      "reason": "Confirmed speaker name; timestamps unchanged"
    }
  ]
}
```

## Requirements

- Times are seconds from the start of the source media.
- `start` is inclusive and `end` is exclusive.
- Word entries remain chronological and non-overlapping.
- Corrections change display text only. They never fabricate or move timing.
- Filler words remain in the normalized transcript so the take-selection pass can find them.
- Low-confidence names, numbers, clinical terms, product claims, and legal phrases are flagged for human or source verification.
- Speaker labels are included when more than one person is audible.

## Privacy selection

Use local transcription by default for sensitive footage. Before using an external provider, establish:

1. the user authorized the upload
2. the provider and data-retention terms are acceptable
3. the footage contains no prohibited protected information
4. credentials are available without copying them into project artifacts

If those conditions are not satisfied, pause transcription but continue safe inventory and project setup work.

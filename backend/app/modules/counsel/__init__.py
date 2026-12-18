"""Counsel pages: a public, factual page per advocate name per court, built from the judgment corpus.

The court's published orders and judgments record who appeared as counsel. This module groups those
appearances by (court, name) into `counsel_pages`, serves each as a public HTML page under
/advocates/<court>/<name>/ ("312 Allahabad High Court orders name Ramakar Shukla as counsel"), lets the
advocate claim the page (linking it to their VidhiSangh profile) or have it taken down, and lets the
invitation email say "your orders are already here" instead of "join a new network".

Within Bar Council of India Rule 36: the page is court record, not advertising. It carries no fees,
no outcomes, no ratings, no reviews and no "hire" button; a claimed page shows only what the member's
public profile already shows.
"""

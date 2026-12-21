from django.contrib.postgres.operations import BtreeGistExtension
from django.db import migrations
from pgvector.django import VectorExtension


class Migration(migrations.Migration):
    """vector (embeddings) and btree_gist (viewing overlap exclusion constraints)."""

    initial = True
    dependencies: list = []
    run_before = [("catalog", "0001_initial"), ("viewings", "0001_initial")]
    operations = [VectorExtension(), BtreeGistExtension()]

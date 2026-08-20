from django.db import models

# Create your models here.

class Page(models.Model):
    page_id = models.PositiveIntegerField(primary_key=True)
    page_title = models.CharField(max_length=255, db_index=True)
    links = models.ManyToManyField("self", symmetrical=False, related_name="linked_from")

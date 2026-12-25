from rest_framework import serializers
from .models import SealAsset,SealedArtifact
class SealSerializer(serializers.ModelSerializer):
    class Meta:
        model=SealAsset
        fields=['id','name','created_at','active']
        read_only_fields=fields
class ArtifactSerializer(serializers.ModelSerializer):
    class Meta:
        model=SealedArtifact
        fields=['id','version','approval','seal','sha256','created_at']
        read_only_fields=fields

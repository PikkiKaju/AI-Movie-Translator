import math

from django.contrib.auth import get_user_model, password_validation
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers

from .const import SUPPORTED_LANGUAGE_LEVELS, SUPPORTED_LANGUAGES


class RegisterSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=150)
    email = serializers.EmailField(max_length=150)
    password = serializers.CharField(write_only=True, min_length=8, trim_whitespace=False)

    def validate_email(self, value):
        email = value.strip().lower()
        user_model = get_user_model()
        if (
            user_model.objects.filter(email__iexact=email).exists()
            or user_model.objects.filter(username__iexact=email).exists()
        ):
            raise serializers.ValidationError("An account with this email already exists.")
        return email

    def validate(self, attrs):
        user_model = get_user_model()
        candidate = user_model(
            username=attrs["email"],
            email=attrs["email"],
            first_name=attrs["name"],
        )
        try:
            password_validation.validate_password(attrs["password"], user=candidate)
        except DjangoValidationError as error:
            raise serializers.ValidationError({"password": error.messages}) from error
        return attrs

    def create(self, validated_data):
        user_model = get_user_model()
        return user_model.objects.create_user(
            username=validated_data["email"],
            email=validated_data["email"],
            first_name=validated_data["name"],
            password=validated_data["password"],
        )


class UserDataSerializer(serializers.Serializer):
    name = serializers.CharField(source="first_name", max_length=150, required=False)
    email = serializers.EmailField(max_length=150, required=False)

    def validate_email(self, value):
        email = value.strip().lower()
        user_model = get_user_model()
        current_user = self.instance
        if current_user and (
            user_model.objects.filter(email__iexact=email).exclude(pk=current_user.pk).exists()
            or user_model.objects.filter(username__iexact=email)
            .exclude(pk=current_user.pk)
            .exists()
        ):
            raise serializers.ValidationError("An account with this email already exists.")
        return email

    def update(self, instance, validated_data):
        updated_fields = []
        if "first_name" in validated_data:
            instance.first_name = validated_data["first_name"]
            updated_fields.append("first_name")
        if "email" in validated_data:
            instance.email = validated_data["email"]
            instance.username = validated_data["email"]
            updated_fields.extend(["email", "username"])
        if updated_fields:
            instance.save(update_fields=updated_fields)
        return instance


class LoginSerializer(serializers.Serializer):
    email = serializers.EmailField(max_length=150)
    password = serializers.CharField(write_only=True, trim_whitespace=False)


class StartProcessingVideoSerializer(serializers.Serializer):
    url = serializers.URLField(required=False)
    file = serializers.FileField(required=False)
    language = serializers.ChoiceField(choices=list(SUPPORTED_LANGUAGES.items()), default="en")
    language_level = serializers.ChoiceField(choices=list(SUPPORTED_LANGUAGE_LEVELS.items()))

    def validate(self, attrs):
        if ("url" in attrs) == ("file" in attrs):
            raise serializers.ValidationError("Provide either a YouTube URL or a video file.")
        return attrs


class VideoTitleSerializer(serializers.Serializer):
    title = serializers.CharField(max_length=255, allow_blank=False, trim_whitespace=True)


class VideoProgressSerializer(serializers.Serializer):
    current_time = serializers.FloatField(min_value=0)
    duration = serializers.FloatField(min_value=0, required=False)
    is_completed = serializers.BooleanField(required=False, default=False)
    subtitle_id = serializers.UUIDField(required=False, allow_null=True)

    def validate_current_time(self, value):
        if not math.isfinite(value):
            raise serializers.ValidationError("Playback position must be a finite number.")
        return value

    def validate_duration(self, value):
        if not math.isfinite(value):
            raise serializers.ValidationError("Video duration must be a finite number.")
        return value

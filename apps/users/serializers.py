from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from rest_framework import serializers

class UserSerializer(serializers.ModelSerializer):
    password=serializers.CharField(write_only=True,required=False,trim_whitespace=False)
    department_name=serializers.CharField(source='department.name',read_only=True,default=None)
    class Meta:
        model=get_user_model()
        fields=['id','username','first_name','last_name','email','department','department_name','is_active','is_staff','password','auth_source']
        read_only_fields=['auth_source']
    def validate(self, attrs):
        actor=self.context['request'].user
        if 'is_staff' in attrs and not actor.is_superuser:
            raise serializers.ValidationError('只有超级管理员可调整管理员身份。')
        if self.instance and self.instance.pk==actor.pk and attrs.get('is_active') is False:
            raise serializers.ValidationError('不能停用当前账号。')
        if self.instance and self.instance.is_superuser and not actor.is_superuser:
            raise serializers.ValidationError('不能修改超级管理员。')
        if self.instance and 'password' in attrs:
            raise serializers.ValidationError('已有账号请使用密码重置操作。')
        if self.instance and self.instance.auth_source=='ldap' and any(k in attrs for k in ['username','first_name','last_name','email','department','is_active']):
            raise serializers.ValidationError('目录账号属性由 AD 同步，请在 AD 中修改。')
        if not self.instance and attrs.get('username','').lower().startswith('ad.'):
            raise serializers.ValidationError('ad. 前缀保留给目录账号。')
        if not self.instance and not attrs.get('email','').strip():
            raise serializers.ValidationError({'email':'新增本地用户必须填写邮箱。'})
        if not self.instance and 'password' not in attrs:
            raise serializers.ValidationError({'password':'新账号需要初始密码。'})
        if attrs.get('password'):
            candidate=get_user_model()(username=attrs.get('username',''),email=attrs.get('email',''))
            validate_password(attrs['password'],candidate)
        return attrs
    def create(self, validated_data):
        password=validated_data.pop('password')
        return get_user_model().objects.create_user(password=password,**validated_data)

class DirectorySerializer(serializers.ModelSerializer):
    name=serializers.SerializerMethodField()
    class Meta:
        model=get_user_model()
        fields=['id','username','name','department']
    def get_name(self,obj): return obj.get_full_name() or obj.username

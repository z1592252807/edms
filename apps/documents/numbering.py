from .models import Project,Document

def next_number(project):
    number=project.document_sequence+1
    while Document.objects.filter(code=f'{project.code}-{number:04d}').exists():
        number+=1
    return number,f'{project.code}-{number:04d}'

def allocate_code(project_id):
    # Called inside document creation transaction. PostgreSQL serializes per project.
    project=Project.objects.select_for_update().get(pk=project_id)
    number,code=next_number(project)
    project.document_sequence=number;project.save(update_fields=['document_sequence'])
    return code

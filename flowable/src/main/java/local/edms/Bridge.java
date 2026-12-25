package local.edms;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import org.flowable.engine.RuntimeService;
import org.flowable.engine.TaskService;
import org.flowable.task.api.Task;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import java.security.MessageDigest;
import java.util.*;

@Service
public class Bridge {
 private final RuntimeService runtime; private final TaskService tasks; private final JdbcTemplate jdbc; private final ObjectMapper json;
 public Bridge(RuntimeService runtime,TaskService tasks,JdbcTemplate jdbc,ObjectMapper json){this.runtime=runtime;this.tasks=tasks;this.jdbc=jdbc;this.json=json;}
 @Transactional
 public Map<String,Object> execute(JsonNode input)throws Exception {
  String command=UUID.fromString(input.path("command_id").asText()).toString();
  String hash=HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(input.toString().getBytes(java.nio.charset.StandardCharsets.UTF_8)));
  // Row insertion and all engine operations share the same datasource/transaction.
  // PostgreSQL advisory transaction lock prevents simultaneous retries from creating duplicates.
  String product; try(var connection=jdbc.getDataSource().getConnection()){product=connection.getMetaData().getDatabaseProductName();}
  if(product.contains("PostgreSQL"))jdbc.queryForList("SELECT pg_advisory_xact_lock(hashtextextended(?,0))",command);
  var prior=jdbc.queryForList("SELECT payload_hash,response FROM edms_bridge_commands WHERE command_id=?",command);
  if(!prior.isEmpty()){
   if(!hash.equals(prior.get(0).get("payload_hash")))throw new IllegalArgumentException("Command payload mismatch");
   return json.readValue((String)prior.get(0).get("response"),Map.class);
  }
  String action=input.path("action").asText();String process;String state="pending";
  if(action.equals("start")){
   if(!input.path("definition_key").asText().equals("edmsApproval"))throw new IllegalArgumentException("Unsupported definition");
   List<String> reviewers=new ArrayList<>();input.path("reviewers").forEach(v->reviewers.add(v.asText()));
   if(reviewers.isEmpty()||reviewers.size()>10||new HashSet<>(reviewers).size()!=reviewers.size())throw new IllegalArgumentException("Invalid reviewers");
   Map<String,Object> vars=new HashMap<>();vars.put("reviewers",reviewers);vars.put("rejected",false);
   String business=UUID.fromString(input.path("business_key").asText()).toString();
   process=runtime.startProcessInstanceByKey("edmsApproval",business,vars).getId();
  }else{
   process=input.path("process_id").asText();if(process.isBlank())throw new IllegalArgumentException("Missing process");
   if(action.equals("decide")){
    Task task=tasks.createTaskQuery().processInstanceId(process).singleResult();
    if(task==null||!Objects.equals(task.getAssignee(),input.path("actor_id").asText()))throw new IllegalArgumentException("Task assignment mismatch");
    String decision=input.path("decision").asText();if(!List.of("approved","rejected").contains(decision))throw new IllegalArgumentException("Invalid decision");
    String comment=input.path("comment").asText();if(comment.length()>2000||(decision.equals("rejected")&&comment.isBlank()))throw new IllegalArgumentException("Invalid comment");
    tasks.addComment(task.getId(),process,comment);
    tasks.complete(task.getId(),Map.of("rejected",decision.equals("rejected")));
    if(runtime.createProcessInstanceQuery().processInstanceId(process).count()==0)state=decision.equals("rejected")?"rejected":"approved";
   }else if(action.equals("cancel")){
    runtime.deleteProcessInstance(process,"Cancelled by EDMS");state="cancelled";
   }else throw new IllegalArgumentException("Invalid action");
  }
  Map<String,Object> response=Map.of("process_id",process,"state",state);
  jdbc.update("INSERT INTO edms_bridge_commands(command_id,payload_hash,response) VALUES (?,?,?)",command,hash,json.writeValueAsString(response));
  return response;
 }
}

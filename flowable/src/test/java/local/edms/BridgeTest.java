package local.edms;
import com.fasterxml.jackson.databind.ObjectMapper;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import java.util.*;
import static org.junit.jupiter.api.Assertions.*;
@SpringBootTest(properties={"spring.datasource.url=jdbc:h2:mem:bridge;DB_CLOSE_DELAY=-1","spring.datasource.username=sa","spring.datasource.password=","edms.api-user=edms-service","edms.api-password=TestingServicePassword123456789"})
class BridgeTest {
 @Autowired Bridge bridge;@Autowired ObjectMapper json;
 Map<String,Object> call(Map<String,Object> request)throws Exception{return bridge.execute(json.valueToTree(request));}
 Map<String,Object> start()throws Exception{return call(Map.of("command_id",UUID.randomUUID().toString(),"action","start","business_key",UUID.randomUUID().toString(),"definition_key","edmsApproval","reviewers",List.of("101","102")));}
 @Test void sequentialAndIdempotent()throws Exception{
  var process=start();String id=(String)process.get("process_id");assertEquals("pending",process.get("state"));
  var command=Map.<String,Object>of("command_id",UUID.randomUUID().toString(),"action","decide","process_id",id,"actor_id","101","decision","approved","comment","Reviewed");
  var result=call(command);assertEquals("pending",result.get("state"));assertEquals(result,call(command));
  var complete=call(Map.of("command_id",UUID.randomUUID().toString(),"action","decide","process_id",id,"actor_id","102","decision","approved","comment","Reviewed"));
  assertEquals("approved",complete.get("state"));
 }
 @Test void rejectStopsLaterSteps()throws Exception{
  var process=start();var response=call(Map.of("command_id",UUID.randomUUID().toString(),"action","decide","process_id",process.get("process_id"),"actor_id","101","decision","rejected","comment","Revise"));assertEquals("rejected",response.get("state"));
 }
 @Test void wrongAssigneeRejected()throws Exception{
  var process=start();assertThrows(IllegalArgumentException.class,()->call(Map.of("command_id",UUID.randomUUID().toString(),"action","decide","process_id",process.get("process_id"),"actor_id","102","decision","approved","comment","Reviewed")));
 }
 @Test void cancelIsIdempotent()throws Exception{
  var process=start();var command=Map.<String,Object>of("command_id",UUID.randomUUID().toString(),"action","cancel","process_id",process.get("process_id"));var result=call(command);assertEquals("cancelled",result.get("state"));assertEquals(result,call(command));
 }
}

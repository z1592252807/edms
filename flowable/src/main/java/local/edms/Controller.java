package local.edms;
import com.fasterxml.jackson.databind.JsonNode;
import org.springframework.web.bind.annotation.*;
import org.springframework.http.ResponseEntity;
import org.springframework.jdbc.core.JdbcTemplate;
import java.util.Map;
@RestController
public class Controller {
 private final Bridge bridge;private final JdbcTemplate jdbc;
 public Controller(Bridge bridge,JdbcTemplate jdbc){this.bridge=bridge;this.jdbc=jdbc;}
 @GetMapping("/health")public Map<String,String> health(){jdbc.queryForObject("SELECT 1",Integer.class);return Map.of("status","ok");}
 @PostMapping("/api/commands")public Map<String,Object> command(@RequestBody JsonNode input)throws Exception{return bridge.execute(input);}
 @ExceptionHandler(IllegalArgumentException.class)public ResponseEntity<?> invalid(){return ResponseEntity.badRequest().body(Map.of("detail","Invalid workflow command"));}
}

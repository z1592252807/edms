package local.edms;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.security.config.Customizer;
import org.springframework.security.config.annotation.web.builders.HttpSecurity;
import org.springframework.security.config.http.SessionCreationPolicy;
import org.springframework.security.core.userdetails.User;
import org.springframework.security.core.userdetails.UserDetailsService;
import org.springframework.security.provisioning.InMemoryUserDetailsManager;
import org.springframework.security.crypto.bcrypt.BCryptPasswordEncoder;
import org.springframework.security.web.SecurityFilterChain;
@Configuration
public class Security {
 @Bean UserDetailsService users(@Value("${edms.api-user}") String user,@Value("${edms.api-password}") String password){
  if(password.length()<20)throw new IllegalArgumentException("Service credential must contain at least 20 characters");
  return new InMemoryUserDetailsManager(User.withUsername(user).password("{bcrypt}"+new BCryptPasswordEncoder().encode(password)).roles("SERVICE").build());
 }
 @Bean SecurityFilterChain chain(HttpSecurity http)throws Exception{
  return http.csrf(csrf->csrf.disable()).sessionManagement(s->s.sessionCreationPolicy(SessionCreationPolicy.STATELESS))
   .authorizeHttpRequests(a->a.requestMatchers("/health").permitAll().anyRequest().hasRole("SERVICE"))
   .httpBasic(Customizer.withDefaults()).build();
 }
}

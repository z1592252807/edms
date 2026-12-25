FROM maven:3.9.9-eclipse-temurin-21 AS build
WORKDIR /src
COPY pom.xml ./
COPY src ./src
RUN mvn -B verify
FROM eclipse-temurin:21-jre-jammy
WORKDIR /app
COPY --from=build /src/target/edms-flowable-0.3.0.jar /app/flowable.jar
USER 10001:10001
EXPOSE 8080
ENTRYPOINT ["java","-XX:MaxRAMPercentage=70","-jar","/app/flowable.jar"]

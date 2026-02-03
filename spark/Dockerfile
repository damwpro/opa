FROM apache/spark:3.5.8

USER root
WORKDIR /app

COPY spark/requirements.txt ./requirements.txt

RUN pip install --upgrade pip && pip install --no-cache-dir -r requirements.txt

RUN curl -L -o /opt/spark/jars/hadoop-aws-3.3.4.jar \
      https://repo1.maven.org/maven2/org/apache/hadoop/hadoop-aws/3.3.4/hadoop-aws-3.3.4.jar \
 && curl -L -o /opt/spark/jars/aws-java-sdk-bundle-1.12.262.jar \
      https://repo1.maven.org/maven2/com/amazonaws/aws-java-sdk-bundle/1.12.262/aws-java-sdk-bundle-1.12.262.jar


COPY common /app/common

# Code Spark Silver
COPY spark /app/spark

ENV PYTHONPATH=/app

ENTRYPOINT ["/opt/spark/bin/spark-submit"]
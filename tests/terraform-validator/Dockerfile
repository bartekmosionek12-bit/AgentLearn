FROM hashicorp/terraform:1.14.0@sha256:3abcdb56739bf9c61a0290cfd1a2e41ef9c3799c0e6fa7f3c467f883367d3ecb
COPY provider.zip /tmp/provider.zip
RUN echo '50ccce39d403ba477943e6652ccb6913092d9dcce1d55533b00b66062888db3d  /tmp/provider.zip' | sha256sum -c - && \
    mkdir -p /mirror/registry.terraform.io/hashicorp/google/7.12.0/linux_amd64 && \
    unzip /tmp/provider.zip -d /mirror/registry.terraform.io/hashicorp/google/7.12.0/linux_amd64 && \
    rm /tmp/provider.zip
COPY terraform.rc /etc/terraform.rc
COPY validate.sh /validate.sh
ENV TF_CLI_CONFIG_FILE=/etc/terraform.rc CHECKPOINT_DISABLE=1 TF_IN_AUTOMATION=1
USER 10001:10001
ENTRYPOINT ["/bin/sh", "/validate.sh"]

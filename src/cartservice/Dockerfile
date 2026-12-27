# Copyright 2021 Google LLC
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#      http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

FROM --platform=$BUILDPLATFORM mcr.microsoft.com/dotnet/sdk:10.0.405-alpine3.25@sha256:13358777d2b00b97ba6b357a97a16907f57a87c36755c8acc78870a0a12f367c AS builder
ARG TARGETARCH
RUN apk add --no-cache gcompat
WORKDIR /app
COPY src/cartservice.csproj .
# Own layer: keeps obj/project.assets.json, so publish skips the restore until the csproj changes.
RUN --mount=type=cache,id=nuget,target=/root/.nuget/packages dotnet restore cartservice.csproj \
    -a $TARGETARCH \
    -p:SelfContained=true \
    -p:PublishSingleFile=true \
    -p:PublishTrimmed=true
COPY src/ .
RUN --mount=type=cache,id=nuget,target=/root/.nuget/packages dotnet publish cartservice.csproj \
    --no-restore \
    -a $TARGETARCH \
    --self-contained true \
    -p:PublishSingleFile=true \
    -p:PublishTrimmed=true \
    -p:TrimMode=full \
    -p:DebugType=none \
    -c release \
    -o /cartservice

FROM mcr.microsoft.com/dotnet/runtime-deps:10.0.16-alpine3.25@sha256:0407eccd905801824396415e639694ef60a470852ad6adfc03bb63b23f78433a
# apk upgrade: the security fixes published since the base image was built.
RUN apk upgrade --no-cache && \
    apk del --no-cache apk-tools && \
    addgroup -g 1000 cartservice && \
    adduser -D -u 1000 -G cartservice cartservice
WORKDIR /app
COPY --from=builder /cartservice .
# .NET puts its libraries inside of one file. This is their list, for Trivy to see them.
COPY --from=builder /app/obj/release/*/linux-*/cartservice.deps.json /usr/share/cartservice/
USER 1000:1000
EXPOSE 7070
ENV DOTNET_EnableDiagnostics=0 \
    ASPNETCORE_HTTP_PORTS=7070
# The Kubernetes probes check health.
HEALTHCHECK NONE
ENTRYPOINT ["/app/cartservice"]

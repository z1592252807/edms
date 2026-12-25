# 第三方组件

Python 依赖见 requirements/base.txt，前端依赖见 frontend/package-lock.json，Java 依赖见 flowable/pom.xml。各组件依其自身许可证使用。

MinIO 固定源码及其 LICENSE 包含在 minio/source.tar.gz 中，构建镜像时复制到 /licenses/MINIO-LICENSE。MinIO、Redis、LibreOffice、Flowable 及各基础镜像的许可证由使用者按实际版本确认。重新分发镜像时同时保留许可证与源码提供义务。

EDMS 自有代码采用 [GNU Affero General Public License v3.0](LICENSE)（仅第 3 版，SPDX 标识为 `AGPL-3.0-only`）。第三方代码及依赖沿用各自许可证。

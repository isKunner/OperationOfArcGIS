<div id="top"></div>
<!--
*** Thanks for checking out the Best-README-Template. If you have a suggestion
*** that would make this better, please fork the repo and create a pull request
*** or simply open an issue with the tag "enhancement".
*** Don't forget to give the project a star!
*** Thanks again! Now go create something AMAZING! :D
-->



<!-- PROJECT SHIELDS -->
<!--
*** I'm using markdown "reference style" links for readability.
*** Reference links are enclosed in brackets [ ] instead of parentheses ( ).
*** See the bottom of this document for the declaration of the reference variables
*** for contributors-url, forks-url, etc. This is an optional, concise syntax you may use.
*** https://www.markdownguide.org/basic-syntax/#reference-style-links
-->
[![Contributors][contributors-shield]][contributors-url]
[![Forks][forks-shield]][forks-url]
[![Stargazers][stars-shield]][stars-url]
[![Issues][issues-shield]][issues-url]
[![MIT License][license-shield]][license-url]
[![LinkedIn][linkedin-shield]][linkedin-url]



<!-- PROJECT LOGO -->
<br />

<div>
  <h3 align="center">OperationOfArcGIS</h3>

  <p align="center">
    Some python codes for ArcGIS
    <br />
    <a href="https://github.com/othneildrew/Best-README-Template"><strong>Explore the docs »</strong></a>
    <br />
    <br />
    <a href="https://github.com/othneildrew/Best-README-Template">View Demo</a>
    ·
    <a href="https://github.com/othneildrew/Best-README-Template/issues">Report Bug</a>
    ·
    <a href="https://github.com/othneildrew/Best-README-Template/issues">Request Feature</a>
  </p>
</div>


# 1. `get_arcgis_current_content.py`

该脚本用于获取 ArcGIS Pro 当前活动视图的内容，并根据视图范围自动决定是直接导出整个范围还是将其分割成多个较小的瓦片进行导出。

## 1.1 `calculate_tile_and_step_size_in_map_units`

*   **功能:** 根据用户指定的目标瓦片物理尺寸（以**米**为单位）和重叠比例，计算该尺寸在当前地图坐标系下的表示。
*   **输入:**
    *   `target_tile_size_meters` (float): 用户期望的瓦片物理大小（单位：米）。
    *   `overlap_ratio` (float): 瓦片之间的重叠比例 (0.0 - 1.0)。
    *   `spatial_ref` (arcpy.SpatialReference): 当前 ArcGIS 地图的数据框空间参考。
*   **处理逻辑:**
    *   **若当前地图为投影坐标系 (Projected):**
        *   直接将 `target_tile_size_meters` 作为瓦片在地图单位（通常是米）下的大小返回。
    *   **若当前地图为地理坐标系 (Geographic):**
        *   将 `target_tile_size_meters` 转换为在指定参考纬度下近似的经纬度跨度（度）。
        *   以经度跨度为准，计算对应的纬度跨度，确保瓦片在地理坐标系中表现为“正方形”（经纬度意义上的正方形）。
*   **输出:**
    *   返回一个元组 `(tile_size_map_unit_x, tile_size_map_unit_y, step_size_map_unit_x, step_size_map_unit_y)`。
    *   这些值的单位与当前地图坐标系一致：
        *   投影坐标系下：单位通常为**米**。
        *   地理坐标系下：单位为**度**。

## 1.2 `get_arcgis_current_content`

*   **功能:** 主执行函数，负责获取视图、计算范围、判断是否分块、执行导出。
*   **关键特性与注意事项:**
    *   **坐标系自适应:** 脚本能够自动识别当前地图是地理坐标系还是投影坐标系，并据此采用合适的逻辑处理范围计算和瓦片大小。
    *   **`distanceTo` 单位:** 特别注意，在本脚本使用的上下文中（ArcGIS Pro 环境）：
        *   如果地图是**地理坐标系 (Geographic)**，`arcpy.PointGeometry.distanceTo()` 方法返回的距离单位是**度**。
        *   如果地图是**投影坐标系 (Projected)**，`arcpy.PointGeometry.distanceTo()` 方法返回的距离单位是**地图的线性单位**（通常是米）。
        *   *(注：此行为可能与 Esri 官方文档描述的“地理坐标系下返回米”有所不同，但根据实际测试结果，脚本按“地理坐标系下返回度”进行处理。)*
    *   **范围判断与分块:**
        *   脚本首先计算当前视图范围在**地图单位**下的最大边长。
        *   然后获取由 `calculate_tile_and_step_size_in_map_units` 计算出的、在**地图单位**下的目标瓦片大小。
        *   通过比较这两个**地图单位**下的值来判断是否需要分块，保证了比较的单位一致性。
    *   **分块逻辑:**
        *   如果计算出的范围小于或等于目标瓦片大小（地图单位），则直接导出整个正方形范围。
        *   否则，按照设定的重叠比例 (`overlap_ratio`) 计算步长（步长 = 瓦片大小 * (1 - 重叠比例)），并在地图单位下进行循环分块导出。
    *   **输出:**
        *   返回一个元组 `(big_base_name, list_of_paths, list_of_names, coordinates)`。
        *   `coordinates`: 始终返回 WGS84 (EPSG:4326) 坐标系下的 `[min_lon, min_lat, max_lon, max_lat]`。

<p align="right">(<a href="#top">back to top</a>)</p>

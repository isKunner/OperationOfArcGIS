#!/usr/bin/env python
# -*- coding:utf-8 -*-
# @FileName: get_arcgis_current_content
# @Time    : 2025/8/18 15:28
# @Author  : Kevin
# @Describe: 获取ArcGIS范围内的视图

import arcpy
import os
import os.path as osp
import math
import logging


# --- 核心函数：根据坐标系类型计算瓦片和步长的地图单位大小 ---
def calculate_tile_and_step_size_in_map_units(spatial_ref, logger, target_tile_size_meters=1000, overlap_ratio=0.1,
                                              reference_latitude_for_geo=35.0):
    """
    计算瓦片大小和步长在当前地图坐标系下的表示。
    对于地理坐标系，返回的是度数；对于投影坐标系，返回的是米。
    这使得调用方可以使用统一的逻辑处理分块。

    Args:
        spatial_ref (arcpy.SpatialReference): 当前地图的数据框空间参考。
        logger (logging.Logger): 日志记录器。
        target_tile_size_meters (float): 目标瓦片的实际大小（米）。
        overlap_ratio (float): 瓦片重叠比例 (0.0 - 1.0)。
        reference_latitude_for_geo (float): 地理坐标系下计算度数时的参考纬度。

    Returns:
        tuple: (tile_size_map_unit_x, tile_size_map_unit_y, step_size_map_unit_x, step_size_map_unit_y)
               如果出错返回 (None, None, None, None)。
    """
    tile_size_map_unit_x = None
    tile_size_map_unit_y = None
    step_size_map_unit_x = None
    step_size_map_unit_y = None

    if not spatial_ref:
        logger.error("传入的空间参考对象为空。")
        return tile_size_map_unit_x, tile_size_map_unit_y, step_size_map_unit_x, step_size_map_unit_y

    if spatial_ref.type == "Projected":
        logger.info(f"检测到投影坐标系 ({spatial_ref.name})，单位为 {spatial_ref.linearUnitName}。")
        # --- 投影坐标系：直接使用目标米数 ---
        tile_size_map_unit_x = target_tile_size_meters
        tile_size_map_unit_y = target_tile_size_meters
        logger.info(
            f"瓦片大小设定为 {target_tile_size_meters} {spatial_ref.linearUnitName} x {target_tile_size_meters} {spatial_ref.linearUnitName}。")

    elif spatial_ref.type == "Geographic":
        # --- 地理坐标系：将目标米数转换为近似的经纬度度数 ---
        logger.info(f"检测到地理坐标系 ({spatial_ref.name})，单位为度。")
        logger.info(f"将以经度为基准，计算 {target_tile_size_meters} 米对应的近似经纬度跨度。")

        # 1. 计算 1000 米在参考纬度下对应的经度跨度
        #    公式：1度经度 ≈ 111320 * cos(lat_rad) 米
        try:
            cos_lat_rad = math.cos(math.radians(reference_latitude_for_geo))
            meters_per_degree_lon = 111320.0 * cos_lat_rad
            if meters_per_degree_lon > 0:
                delta_lon_degrees = target_tile_size_meters / meters_per_degree_lon
            else:
                logger.error("计算经度跨度失败 (cos(lat)=0 at poles?)")
                return tile_size_map_unit_x, tile_size_map_unit_y, step_size_map_unit_x, step_size_map_unit_y

            logger.info(
                f"参考纬度 {reference_latitude_for_geo}° 下，{target_tile_size_meters} 米 ≈ {delta_lon_degrees:.6f} 经度度。")
            logger.info("在地理坐标系中，瓦片将是严格的经纬度正方形。")

            # 2. 纬度跨度直接等于经度跨度 (满足'以经度为基准')
            delta_lat_degrees = delta_lon_degrees
            logger.info(f"因此，纬度跨度也设为 {delta_lat_degrees:.6f} 度。")

            # 3. 设置返回值 (单位: 度)
            tile_size_map_unit_x = delta_lon_degrees
            tile_size_map_unit_y = delta_lat_degrees

        except Exception as e:
            logger.error(f"计算地理坐标系下的瓦片大小时发生异常: {e}")
            return tile_size_map_unit_x, tile_size_map_unit_y, step_size_map_unit_x, step_size_map_unit_y

    else:
        logger.warning(f"不支持的坐标系类型: {spatial_ref.type}。将尝试使用默认值。")
        # 可以选择返回 None 或者 默认值
        return tile_size_map_unit_x, tile_size_map_unit_y, step_size_map_unit_x, step_size_map_unit_y

    # --- 统一计算步长 (无论地理还是投影) ---
    # 步长 = 瓦片大小 * (1 - 重叠率)
    if tile_size_map_unit_x is not None and tile_size_map_unit_y is not None:
        step_size_map_unit_x = tile_size_map_unit_x * (1.0 - overlap_ratio)
        step_size_map_unit_y = tile_size_map_unit_y * (1.0 - overlap_ratio)
        logger.info(f"最终瓦片大小 (地图单位): X={tile_size_map_unit_x:.6f}, Y={tile_size_map_unit_y:.6f}")
        logger.info(f"最终步长 (地图单位): X={step_size_map_unit_x:.6f}, Y={step_size_map_unit_y:.6f}")
    else:
        logger.error("未能成功计算瓦片大小，无法计算步长。")
        return None, None, None, None

    return tile_size_map_unit_x, tile_size_map_unit_y, step_size_map_unit_x, step_size_map_unit_y

def get_arcgis_current_content(root_path: str, tile_size_m=1000, overlap_ratio=0.1, output_size=1024, dpi=30):
    """
    获取ArcGIS当前视图内容并根据范围自动分块裁剪

    参数:
        save_root_path: 保存根路径
        tile_size_m: 分块大小(米)，默认1km×1km
        overlap_ratio: 重叠率，默认30%
        output_size: 输出图像大小，默认为1024*1024
        dpi: 输出图像的dpi
        ref_lat_for_geo: 用于地理坐标系计算的参考纬度（度），默认35.0
    返回:
        若未分块，返回(save_path, base_name)
        若已分块，返回所有分块路径列表和基础名称，校正纬度对经度距离的影响
    """

    logger = logging.getLogger(__name__)
    logger.setLevel(logging.INFO)

    if not logger.handlers:
        formatter = logging.Formatter(
            "%(asctime)s - %(filename)s:%(lineno)d - %(name)s - %(levelname)s - %(message)s"
        )

        # --- 添加 FileHandler 写入日志文件 ---
        log_file_path = os.path.join(root_path, f"get_arcigs_current_content.log")
        fh = logging.FileHandler(log_file_path)
        fh.setLevel(logging.INFO)
        fh.setFormatter(formatter)
        logger.addHandler(fh)

    aprx = arcpy.mp.ArcGISProject("CURRENT")
    view = aprx.activeView
    extent = view.camera.getExtent()

    # 获取地图空间参考
    map_obj = view.map
    spatial_ref = map_obj.spatialReference
    unit = '°' if spatial_ref.type == 'Geographic' else 'm'
    logger.info(f"当前地图空间参考: {spatial_ref.name} (类型: {spatial_ref.type})")

    # 计算宽度和高度(米)
    point_bl = arcpy.Point(extent.XMin, extent.YMin)
    point_br = arcpy.Point(extent.XMax, extent.YMin)
    point_tl = arcpy.Point(extent.XMin, extent.YMax)

    geom_bl = arcpy.PointGeometry(point_bl, spatial_ref)
    geom_br = arcpy.PointGeometry(point_br, spatial_ref)
    geom_tl = arcpy.PointGeometry(point_tl, spatial_ref)

    try:
        dist_width = geom_bl.distanceTo(geom_br)
        dist_height = geom_bl.distanceTo(geom_tl)
    except Exception as e:
        logger.error(f"计算范围实际距离时出错: {e}")
        return

    # 获取中心点坐标和基础名称
    center_x = (extent.XMin + extent.XMax) / 2
    center_y = (extent.YMin + extent.YMax) / 2

    # 转换为经纬度坐标
    if spatial_ref.type == "Projected":
        point_geometry = arcpy.PointGeometry(arcpy.Point(center_x, center_y), spatial_ref)
        geographic_sr = arcpy.SpatialReference(4326)  # WGS 1984
        geographic_point = point_geometry.projectAs(geographic_sr)
        lon, lat = geographic_point.firstPoint.X, geographic_point.firstPoint.Y
    else:
        lon, lat = center_x, center_y

    # 格式化经纬度为4位小数
    lon_str = f"{lon:.4f}"
    lat_str = f"{lat:.4f}"
    lat_formatted = lat_str.replace('.', '')
    lon_formatted = lon_str.replace('.', '')
    big_base_name = f"{lat_formatted}_{lon_formatted}"

    root_path = osp.join(root_path, big_base_name)

    if not os.path.exists(root_path):
        os.makedirs(root_path)

    # --- 计算地图单位下的瓦片大小和步长 ---
    ts_x, ts_y, ss_x, ss_y = calculate_tile_and_step_size_in_map_units(spatial_ref, logger=logger, target_tile_size_meters=tile_size_m, overlap_ratio=overlap_ratio, reference_latitude_for_geo=lat)
    if any(val is None for val in [ts_x, ts_y, ss_x, ss_y]):
        logger.error("无法确定地图单位下的瓦片/步长大小。")
        return None, [], [], []

    # 计算当前范围的最大边长，用于确定正方形边界
    max_side = max(dist_width, dist_height)

    # 计算正方形范围的一半边长（从中心向两边扩展）
    half_side = max_side / 2

    # 计算正方形范围（确保是正方形）
    square_x_min = center_x - half_side
    square_x_max = center_x + half_side
    square_y_min = center_y - half_side
    square_y_max = center_y + half_side

    # 更新范围为正方形
    square_extent = arcpy.Extent(square_x_min, square_y_min, square_x_max, square_y_max)

    # 计算四个角点的经纬度
    # 左下角
    lb_point = arcpy.PointGeometry(arcpy.Point(square_x_min, square_y_min), spatial_ref)
    if spatial_ref.type == "Projected":
        lb_geo_point = lb_point.projectAs(arcpy.SpatialReference(4326))
    else:
        lb_geo_point = lb_point
    lon_min, lat_min = lb_geo_point.firstPoint.X, lb_geo_point.firstPoint.Y

    # 右上角
    rt_point = arcpy.PointGeometry(arcpy.Point(square_x_max, square_y_max), spatial_ref)
    if spatial_ref.type == "Projected":
        rt_geo_point = rt_point.projectAs(arcpy.SpatialReference(4326))
    else:
        rt_geo_point = rt_point
    lon_max, lat_max = rt_geo_point.firstPoint.X, rt_geo_point.firstPoint.Y

    coordinates = [lon_min, lat_min, lon_max, lat_max]

    # 记录日志
    logger.info(f"初始地理范围，经纬度范围: "
                f"Lon({extent.XMin:.60f} ~ {extent.XMax:.6f}), "
                f"Lat({extent.YMin:.6f} ~ {extent.YMax:.6f})")
    logger.info(f"实际范围大小: 宽{dist_width:.2f}{unit}, 高{dist_height:.2f}{unit}")
    logger.info(f"计算得到的正方形范围: {max_side:.2f}{unit} x {max_side:.2f}{unit}")
    logger.info(f"中心点坐标: ({center_x:.6f}, {center_y:.6f})")
    logger.info(f"中心点经纬度: ({lon:.6f}, {lat:.6f})")
    logger.info(f"基础文件名: {big_base_name}")

    # 如果范围小于等于设定的分块大小，直接导出正方形范围
    if max_side <= ts_x:
        save_path = os.path.join(root_path, f"{big_base_name}_child_Google.tif")

        # 设置视图为正方形范围
        view.camera.setExtent(square_extent)

        view.exportToTIFF(
            save_path,
            width=output_size,
            height=output_size,
            resolution=dpi,
            color_mode="24-BIT_TRUE_COLOR",
            geoTIFF_tags=True
        )
        return big_base_name, [save_path], [f"{big_base_name}_child"], coordinates

    # 否则进行分块裁剪
    logger.info(f"范围超过{ts_x}{unit}×{ts_x}{unit}，进行分块裁剪")

    # --- 计算分块参数 ---
    # 1. 计算最终的步长 (地图单位)
    final_step_size_x = ss_x
    final_step_size_y = ss_y
    final_tile_size_x = ts_x
    final_tile_size_y = ts_y
    logger.info(f"最终瓦片大小 ({unit}): X={final_tile_size_x:.6f}, Y={final_tile_size_y:.6f}")
    logger.info(f"最终步长 ({unit}): X={final_step_size_x:.6f}, Y={final_step_size_y:.6f}")

    # 2. 计算瓦片数量 (使用地图单位和最终步长)
    if final_step_size_x > 0:  # 防止除零
        # 注意：这里使用最终的瓦片大小和步长进行计算
        num_tiles_x = max(1, math.ceil((square_x_max - square_x_min - final_tile_size_x) / final_step_size_x) + 1)
    else:
        num_tiles_x = 1
    if final_step_size_y > 0:
        num_tiles_y = max(1, math.ceil((square_y_max - square_y_min - final_tile_size_y) / final_step_size_y) + 1)
    else:
        num_tiles_y = 1

    logger.info(f"分块方案: {num_tiles_x} (宽) × {num_tiles_y} (高) = 共 {num_tiles_x * num_tiles_y} 块")

    # --- 准备循环 ---
    tile_paths = []
    small_base_names = []
    original_extent = view.camera.getExtent()

    try:
        for i in range(num_tiles_x):
            for j in range(num_tiles_y):
                try:
                    # --- 计算当前瓦片范围 (地图单位) ---
                    # 无论投影还是地理，都使用统一的 X/Y 方向计算
                    tile_x_min = square_x_min + i * final_step_size_x
                    tile_y_min = square_y_min + j * final_step_size_y
                    tile_x_max = tile_x_min + final_tile_size_x
                    tile_y_max = tile_y_min + final_tile_size_y

                    # --- 边界检查 ---
                    tile_x_max = min(tile_x_max, square_x_max)
                    tile_y_max = min(tile_y_max, square_y_max)
                    if tile_x_max <= tile_x_min or tile_y_max <= tile_y_min:
                        logger.warning(f"瓦片 {i},{j} 计算出无效范围，跳过。")
                        continue

                    # --- 计算瓦片中心点 (用于文件名) ---
                    tile_center_x_map = (tile_x_min + tile_x_max) / 2
                    tile_center_y_map = (tile_y_min + tile_y_max) / 2
                    if spatial_ref.type == "Projected":
                        tile_point_geo = arcpy.PointGeometry(arcpy.Point(tile_center_x_map, tile_center_y_map),
                                                             spatial_ref).projectAs(arcpy.SpatialReference(4326))
                        tile_lon, tile_lat = tile_point_geo.firstPoint.X, tile_point_geo.firstPoint.Y
                    else:  # Geographic
                        tile_lon, tile_lat = tile_center_x_map, tile_center_y_map  # 中心点本身就是经纬度

                    # --- 生成文件名 ---
                    tile_lat_str = f"{tile_lat:.4f}".replace('.', '')
                    tile_lon_str = f"{tile_lon:.4f}".replace('.', '')
                    base_name = f"{tile_lat_str}_{tile_lon_str}"
                    tile_name = f"{base_name}_Google.tif"
                    tile_path = os.path.join(root_path, tile_name)

                    # --- 设置视图并导出 ---
                    tile_extent = arcpy.Extent(tile_x_min, tile_y_min, tile_x_max, tile_y_max)
                    view.camera.setExtent(tile_extent)

                    view.exportToTIFF(
                        tile_path,
                        width=output_size,
                        height=output_size,
                        resolution=dpi,
                        color_mode="24-BIT_TRUE_COLOR",
                        geoTIFF_tags=True
                    )
                    logger.debug(f"成功导出分块 {i},{j} ({base_name}): {tile_path}")  # 改为 debug 级别，避免 info 过多

                    tile_paths.append(tile_path)
                    small_base_names.append(base_name)

                except Exception as inner_e:
                    logger.error(f"处理分块 {i},{j} 时发生错误: {inner_e}")
    finally:
        try:
            view.camera.setExtent(original_extent)
            logger.info("已恢复原始视图范围。")
        except Exception as restore_e:
            logger.error(f"恢复原始视图范围时出错: {restore_e}")

    logger.info(f"分块导出完成。共导出 {len(tile_paths)} 个文件。")
    return big_base_name, tile_paths, small_base_names, coordinates

save_root_path = r"C:\Users\Kevin\Desktop\test"
if not os.path.exists(save_root_path):
    os.makedirs(save_root_path)
get_arcgis_current_content(root_path=save_root_path)
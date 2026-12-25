package pro.yapro.katya3;

/** Версия приложения — единственное место, где она записана. tools/build_apk.sh берёт её отсюда (versionName и
 *  versionCode = мажор·10000 + минор·100 + патч — каждая часть меньше 100); её же видят отчёт о падении (App.java),
 *  User-Agent запросов (Net.java) и интерфейс через YaPro_Katya_3.info() (Bridge.java). */
public final class BuildInfo {
    public static final String VERSION = "1.0.0";
    private BuildInfo() { }
}

from pages.base_page import BasePage


class InventoryPage(BasePage):
    INVENTORY_LIST = ".inventory_list"
    INVENTORY_ITEM = ".inventory_item"
    ITEM_NAME      = ".inventory_item_name"

    def is_loaded(self) -> bool:
        return self.is_visible(self.INVENTORY_LIST)

    def get_item_count(self) -> int:
        return self.page.locator(self.INVENTORY_ITEM).count()

    def get_item_names(self) -> list[str]:
        return self.page.locator(self.ITEM_NAME).all_inner_texts()
